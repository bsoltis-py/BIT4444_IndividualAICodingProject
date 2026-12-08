from types import SimpleNamespace

import pytest


def login(client, username, password):
    response = client.post(
        '/api/login', json={'username': username, 'password': password}
    )
    assert response.status_code == 200


def suppress_notifications(monkeypatch):
    import app.views as views

    monkeypatch.setattr(
        views, 'record_time_card_notification',
        lambda *args, **kwargs: None,
    )


def test_course_mutations_are_audited_and_filters_apply(client):
    login(client, 'admin', 'admin123')
    created = client.post(
        '/api/courses', json={'name': 'Audit Course', 'code': 'AUD444'}
    )
    assert created.status_code == 201
    course_id = created.get_json()['id']

    updated = client.put(
        f'/api/courses/{course_id}',
        json={'name': 'Updated Audit Course', 'code': 'AUD445'},
    )
    assert updated.status_code == 200
    deleted = client.delete(f'/api/courses/{course_id}')
    assert deleted.status_code == 200

    unfiltered = client.get(
        '/admin/audit',
        query_string={'format': 'json', 'entity_type': 'course', 'actor_id': '1'},
    )
    matching = [
        row for row in unfiltered.get_json() if row['entity_id'] == course_id
    ]
    logged_date = matching[0]['timestamp'][:10]
    response = client.get(
        '/admin/audit',
        query_string={
            'format': 'json',
            'entity_type': 'course',
            'actor_id': '1',
            'start_date': logged_date,
            'end_date': logged_date,
        },
    )
    assert response.status_code == 200
    assert response.is_json
    records = [
        row for row in response.get_json() if row['entity_id'] == course_id
    ]
    assert [row['action'] for row in records] == ['delete', 'update', 'create']
    assert all(row['actor_username'] == 'admin' for row in records)
    assert records[1]['details'] == {
        'changes': {'name': 'Updated Audit Course', 'code': 'AUD445'}
    }

    filtered = client.get(
        '/admin/audit',
        query_string={'format': 'json', 'entity_type': 'user'},
    )
    assert filtered.status_code == 200
    assert all(row['entity_type'] == 'user' for row in filtered.get_json())
    api_response = client.get(
        '/admin/audit?entity_type=course',
        headers={'Accept': 'application/json'},
    )
    assert api_response.is_json
    assert all(
        row['entity_type'] == 'course' for row in api_response.get_json()
    )


def test_failed_audit_rolls_back_the_entity_change(client, monkeypatch):
    import app.views as views
    from app import get_db

    login(client, 'ta_john', 'ta1234')
    cursor = get_db().cursor()
    cursor.execute(
        'SELECT COUNT(*) FROM time_cards WHERE user_id=? AND date=?',
        (2, '2024-09-25'),
    )
    existing_cards = cursor.fetchone()[0]
    cursor.close()

    def fail_serialization(_details):
        raise RuntimeError('audit serialization failed')

    monkeypatch.setattr(
        views, 'json', SimpleNamespace(dumps=fail_serialization)
    )
    with pytest.raises(RuntimeError, match='audit serialization failed'):
        client.post(
            '/api/time_cards',
            data='{"course_id":1,"date":"2024-09-25","hours":2}',
            content_type='application/json',
        )

    cursor = get_db().cursor()
    cursor.execute(
        'SELECT COUNT(*) FROM time_cards WHERE user_id=? AND date=?',
        (2, '2024-09-25'),
    )
    assert cursor.fetchone()[0] == existing_cards
    cursor.close()


def test_time_card_audit_and_browser_dashboard_show_review_and_deletion(
    client, monkeypatch
):
    suppress_notifications(monkeypatch)
    login(client, 'ta_john', 'ta1234')
    created = client.post('/api/time_cards', json={
        'course_id': 1, 'date': '2024-09-22', 'hours': 2,
    })
    card_id = created.get_json()['id']
    assert client.post(f'/api/time_cards/{card_id}/submit').status_code == 200

    client.post('/api/logout')
    login(client, 'faculty', 'faculty123')
    assert client.post(f'/api/time_cards/{card_id}/approve').status_code == 200

    client.post('/api/logout')
    login(client, 'ta_jane', 'ta1234')
    deleted_card = client.post('/api/time_cards', json={
        'course_id': 2, 'date': '2024-09-23', 'hours': 1,
    }).get_json()['id']
    assert client.delete(f'/api/time_cards/{deleted_card}').status_code == 200
    from app import get_db
    deleted = get_db().execute(
        'SELECT status, cancelled_by, cancelled_at, deleted_at '
        'FROM time_cards WHERE id=?',
        (deleted_card,),
    ).fetchone()
    assert deleted['status'] == 'draft'
    assert deleted['cancelled_by'] is None
    assert deleted['cancelled_at'] is None
    assert deleted['deleted_at'] is not None

    client.post('/api/logout')
    login(client, 'admin', 'admin123')
    page = client.get('/admin/audit')
    assert page.status_code == 200
    assert b'<!doctype html>' in page.data.lower()
    assert b'ta_john' in page.data
    assert b'Introduction to Programming' in page.data
    assert b'faculty' in page.data
    assert b'Approved by / at' in page.data
    assert b'Card: Yes' in page.data
    assert b'href="/admin/audit"' in page.data

    records = client.get(
        '/admin/audit',
        query_string={'format': 'json', 'entity_type': 'time_card'},
    ).get_json()
    card_records = [row for row in records if row['entity_id'] == card_id]
    assert [row['action'] for row in card_records] == [
        'approve', 'submit', 'create'
    ]
    assert [row['actor_username'] for row in card_records] == [
        'faculty', 'ta_john', 'ta_john'
    ]
    assert card_records[0]['details']['status'] == 'approved'
    delete_records = [row for row in records if row['entity_id'] == deleted_card]
    assert delete_records[0]['action'] == 'delete'
    assert delete_records[0]['actor_username'] == 'ta_jane'


def test_user_and_rejection_cancellation_actions_are_audited(
    client, monkeypatch
):
    suppress_notifications(monkeypatch)
    login(client, 'admin', 'admin123')
    created_user = client.post('/api/users', json={
        'username': 'audit_user', 'password': 'temporary', 'role': 'TA_STUDENT',
    })
    user_id = created_user.get_json()['id']
    assert client.put(
        f'/api/users/{user_id}', json={'role': 'TA_MANAGER'}
    ).status_code == 200
    assert client.delete(f'/api/users/{user_id}').status_code == 200
    user_events = client.get(
        '/admin/audit',
        query_string={
            'format': 'json', 'entity_type': 'user',
            'actor_id': '1',
        },
    ).get_json()
    user_events = [event for event in user_events if event['entity_id'] == user_id]
    assert [event['action'] for event in user_events] == [
        'delete', 'update', 'create'
    ]

    client.post('/api/logout')
    login(client, 'ta_john', 'ta1234')
    card_id = client.post('/api/time_cards', json={
        'course_id': 1, 'date': '2024-09-24', 'hours': 2,
    }).get_json()['id']
    assert client.put(
        f'/api/time_cards/{card_id}', json={'hours': 3}
    ).status_code == 200
    assert client.post(f'/api/time_cards/{card_id}/submit').status_code == 200
    assert client.delete(f'/api/time_cards/{card_id}').status_code == 400

    client.post('/api/logout')
    login(client, 'faculty', 'faculty123')
    assert client.post(
        f'/api/time_cards/{card_id}/reject',
        json={'rejection_reason': '   '},
    ).status_code == 400
    assert client.post(
        f'/api/time_cards/{card_id}/reject',
        json={'rejection_reason': 'Please correct the hours.'},
    ).status_code == 200
    client.post('/api/logout')
    login(client, 'ta_john', 'ta1234')
    assert client.post(f'/api/time_cards/{card_id}/submit').status_code == 200
    client.post('/api/logout')
    login(client, 'faculty', 'faculty123')
    assert client.post(
        f'/api/time_cards/{card_id}/cancel_review'
    ).status_code == 200

    client.post('/api/logout')
    login(client, 'admin', 'admin123')
    card_events = client.get(
        '/admin/audit',
        query_string={'format': 'json', 'entity_type': 'time_card'},
    ).get_json()
    card_events = [event for event in card_events if event['entity_id'] == card_id]
    assert [event['action'] for event in card_events] == [
        'cancel', 'submit', 'reject', 'submit', 'update', 'create'
    ]
    assert card_events[2]['details']['rejection_reason'] == (
        'Please correct the hours.'
    )
    assert card_events[0]['actor_username'] == 'faculty'


def test_audit_dashboard_access_and_filter_validation(client):
    unauthenticated = client.get('/admin/audit')
    assert unauthenticated.status_code == 302
    assert unauthenticated.headers['Location'].endswith('/login')
    assert client.get('/admin/audit?format=json').status_code == 401

    login(client, 'ta_john', 'ta1234')
    assert client.get('/admin/audit?format=json').status_code == 403
    page = client.get('/admin/audit', follow_redirects=True)
    assert b'Administrator access required.' in page.data
    assert b'<html' in page.data.lower()

    client.post('/api/logout')
    login(client, 'admin', 'admin123')
    invalid = client.get(
        '/admin/audit',
        query_string={'format': 'json', 'start_date': 'not-a-date'},
    )
    assert invalid.status_code == 400
    assert invalid.get_json()['error'] == 'Invalid filters'
