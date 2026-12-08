import pytest

def login_ta(client, username='ta_john', password='ta1234'):
    resp = client.post('/api/login', json={'username': username, 'password': password})
    assert resp.status_code == 200

def test_create_time_card_form_success(client):
    login_ta(client)
    # Post form data
    resp = client.post('/time_cards', data={
        'course_id': 1,
        'date': '2024-09-10',
        'hours': '5'
    }, follow_redirects=True)
    assert resp.status_code == 200
    # Success flash message should be present in page
    assert b'Time card created' in resp.data
    # New card should be listed
    assert b'2024-09-10' in resp.data

def test_create_time_card_form_future_date_error(client):
    login_ta(client)
    resp = client.post('/time_cards', data={
        'course_id': 1,
        'date': '2100-01-01',
        'hours': '2'
    }, follow_redirects=True)
    assert resp.status_code == 200
    # Error message should be displayed
    assert b'Date cannot be in the future' in resp.data
    # Card should not be listed
    assert b'2100-01-01' not in resp.data
