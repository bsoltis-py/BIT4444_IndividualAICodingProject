def create_submitted_card(client, username='ta_john'):
    client.post('/api/login', json={'username': username, 'password': 'ta1234'})
    response = client.post('/api/time_cards', json={
        'course_id': 1,
        'date': '2024-09-20',
        'hours': 2,
    })
    card_id = response.get_json()['id']
    assert client.post(f'/api/time_cards/{card_id}/submit').status_code == 200
    return card_id


def read_card(card_id):
    from app import get_db

    cur = get_db().cursor()
    cur.execute('SELECT * FROM time_cards WHERE id=?', (card_id,))
    row = cur.fetchone()
    cur.close()
    return dict(row)


def test_ta_can_submit_draft_from_my_time_cards(client):
    client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    created = client.post('/api/time_cards', json={
        'course_id': 1,
        'date': '2024-09-21',
        'hours': 2,
    })
    card_id = created.get_json()['id']

    response = client.post(f'/time_cards/{card_id}/submit', follow_redirects=True)

    assert response.status_code == 200
    assert b'Time card submitted for review.' in response.data
    card = read_card(card_id)
    assert card['status'] == 'submitted'
    assert card['submitted_by'] == 2
    assert card['submitted_at'] is not None


def test_faculty_login_and_review_page_show_joined_card_data(client):
    card_id = create_submitted_card(client)

    response = client.post(
        '/login',
        data={'username': 'faculty', 'password': 'faculty123'},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b'Review Time Cards' in response.data
    assert b'ta_john' in response.data
    assert b'Introduction to Programming' in response.data
    assert b'name="rejection_reason"' in response.data
    assert b'required' in response.data
    assert b'href="/review_time_cards"' in response.data
    assert f'/review_time_cards/{card_id}/approve'.encode() in response.data


def test_faculty_approve_action_redirects_with_flash(client):
    card_id = create_submitted_card(client)
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})

    response = client.post(
        f'/review_time_cards/{card_id}/approve', follow_redirects=True
    )

    assert response.status_code == 200
    assert b'Time card approved.' in response.data
    card = read_card(card_id)
    assert card['status'] == 'approved'
    assert card['approved_by'] == 4
    assert card['approved_at'] is not None


def test_faculty_reject_requires_reason_and_shows_rejection_reason(client):
    card_id = create_submitted_card(client)
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})

    missing_reason = client.post(
        f'/review_time_cards/{card_id}/reject',
        follow_redirects=True,
    )
    assert missing_reason.status_code == 200
    assert b'A rejection reason is required.' in missing_reason.data
    assert read_card(card_id)['status'] == 'submitted'

    whitespace_reason = client.post(
        f'/review_time_cards/{card_id}/reject',
        data={'rejection_reason': '   '},
        follow_redirects=True,
    )
    assert b'A rejection reason is required.' in whitespace_reason.data
    assert read_card(card_id)['status'] == 'submitted'

    rejected = client.post(
        f'/review_time_cards/{card_id}/reject',
        data={'rejection_reason': 'Please correct the hours.'},
        follow_redirects=True,
    )
    assert rejected.status_code == 200
    assert b'Time card rejected and returned to draft.' in rejected.data
    card = read_card(card_id)
    assert card['status'] == 'draft'
    assert card['rejected_by'] == 4
    assert card['rejected_at'] is not None
    assert card['rejection_reason'] == 'Please correct the hours.'

    client.post('/api/logout')
    client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    my_cards = client.get('/time_cards')
    assert b'Please correct the hours.' in my_cards.data


def test_faculty_cancel_action_redirects_with_flash(client):
    card_id = create_submitted_card(client)
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})

    response = client.post(
        f'/review_time_cards/{card_id}/cancel', follow_redirects=True
    )

    assert response.status_code == 200
    assert b'Time card cancelled.' in response.data
    card = read_card(card_id)
    assert card['status'] == 'cancelled'
    assert card['cancelled_by'] == 4
    assert card['cancelled_at'] is not None


def test_ta_is_redirected_from_faculty_review_page_and_actions(client):
    card_id = create_submitted_card(client, username='ta_jane')

    page = client.get('/review_time_cards', follow_redirects=True)
    assert page.status_code == 200
    assert b'Faculty access required.' in page.data
    assert b'<!doctype html>' in page.data.lower()
    assert b'"error"' not in page.data
    assert b'href="/review_time_cards"' not in page.data

    blocked_action = client.post(
        f'/review_time_cards/{card_id}/approve', follow_redirects=True
    )
    assert blocked_action.status_code == 200
    assert b'Faculty access required.' in blocked_action.data
    assert read_card(card_id)['status'] == 'submitted'
