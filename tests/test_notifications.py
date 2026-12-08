def create_and_submit_card(client, date):
    client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    created = client.post('/api/time_cards', json={
        'course_id': 1,
        'date': date,
        'hours': 2,
    })
    card_id = created.get_json()['id']
    submitted = client.post(f'/api/time_cards/{card_id}/submit')
    assert submitted.status_code == 200
    return card_id


def test_time_card_events_log_emails_and_show_toasts_to_ta(client):
    approved_id = create_and_submit_card(client, '2024-09-22')

    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    assert client.post(f'/api/time_cards/{approved_id}/approve').status_code == 200

    rejected_id = create_and_submit_card(client, '2024-09-23')
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    assert client.post(
        f'/api/time_cards/{rejected_id}/reject',
        json={'rejection_reason': 'Please correct the hours.'},
    ).status_code == 200

    cancelled_id = create_and_submit_card(client, '2024-09-24')
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    assert client.post(f'/api/time_cards/{cancelled_id}/cancel_review').status_code == 200

    from app import get_db

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        'SELECT event_type, recipient_user_id, subject, body FROM email_log ORDER BY id'
    )
    emails = [dict(row) for row in cursor.fetchall()]
    cursor.execute(
        'SELECT event_type, recipient_user_id, message FROM in_app_notifications ORDER BY id'
    )
    notifications = [dict(row) for row in cursor.fetchall()]
    cursor.close()

    expected_events = ['submitted', 'approved', 'submitted', 'rejected', 'submitted', 'cancelled']
    assert [email['event_type'] for email in emails] == expected_events
    assert all(email['recipient_user_id'] == 2 for email in emails)
    assert all(email['subject'] and email['body'] for email in emails)
    rejection_email = emails[3]
    assert rejection_email['subject'] == 'Time card returned for correction'
    assert 'Please correct the hours.' in rejection_email['body']
    assert [notice['event_type'] for notice in notifications] == expected_events
    assert all(notice['recipient_user_id'] == 2 for notice in notifications)

    client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    response = client.get('/time_cards')
    assert response.status_code == 200
    for event_text in (
        'submitted for review',
        'approved',
        'returned to draft',
        'cancelled by faculty',
    ):
        assert event_text.encode() in response.data

    second_page = client.get('/time_cards')
    assert b'cancelled by faculty' not in second_page.data


def test_admin_can_preview_notification_templates_and_logout(client):
    client.post('/api/login', json={'username': 'admin', 'password': 'admin123'})

    response = client.get('/admin/notifications')
    assert response.status_code == 200
    assert b'Email Notification Templates' in response.data
    for event in (b'Submitted', b'Approved', b'Rejected', b'Cancelled'):
        assert event in response.data
    assert b'/logout' in response.data

    logout = client.get('/logout', follow_redirects=True)
    assert logout.status_code == 200
    assert b'Logged out' in logout.data


def test_browser_time_card_actions_record_each_notification(client):
    client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    draft = client.post('/api/time_cards', json={
        'course_id': 1,
        'date': '2024-09-25',
        'hours': 2,
    }).get_json()
    submitted = client.post(
        f"/time_cards/{draft['id']}/submit", follow_redirects=True
    )
    assert b'Time card submitted for review.' in submitted.data

    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    approved = client.post(
        f"/review_time_cards/{draft['id']}/approve", follow_redirects=True
    )
    assert b'Time card approved.' in approved.data

    rejected_id = create_and_submit_card(client, '2024-09-26')
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    rejected = client.post(
        f'/review_time_cards/{rejected_id}/reject',
        data={'rejection_reason': 'Please correct the hours.'},
        follow_redirects=True,
    )
    assert b'Time card rejected and returned to draft.' in rejected.data

    cancelled_id = create_and_submit_card(client, '2024-09-27')
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    cancelled = client.post(
        f'/review_time_cards/{cancelled_id}/cancel', follow_redirects=True
    )
    assert b'Time card cancelled.' in cancelled.data

    from app import get_db

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        '''SELECT event_type FROM email_log
           WHERE time_card_id IN (?, ?, ?) ORDER BY id''',
        (draft['id'], rejected_id, cancelled_id),
    )
    events = [row['event_type'] for row in cursor.fetchall()]
    cursor.close()
    assert events == [
        'submitted', 'approved', 'submitted', 'rejected', 'submitted', 'cancelled'
    ]
