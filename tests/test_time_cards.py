import json

def test_ta_time_card_crud(client):
    # Login as TA John (password "ta1234")
    resp = client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    assert resp.status_code == 200
    # Create a new time card (valid)
    create_resp = client.post('/api/time_cards', json={
        'course_id': 1,
        'date': '2024-09-10',
        'hours': 5
    })
    assert create_resp.status_code == 201
    card = create_resp.get_json()
    card_id = card['id']
    # List own cards should include the new one
    list_resp = client.get('/api/time_cards')
    assert list_resp.status_code == 200
    cards = list_resp.get_json()
    assert any(c['id'] == card_id for c in cards)
    # Update the card (change hours)
    upd_resp = client.put(f'/api/time_cards/{card_id}', json={'hours': 6})
    assert upd_resp.status_code == 200
    # Delete (cancel) the card
    del_resp = client.delete(f'/api/time_cards/{card_id}')
    assert del_resp.status_code == 200
    # Ensure it no longer appears in list
    list2 = client.get('/api/time_cards').get_json()
    assert not any(c['id'] == card_id for c in list2)

def test_time_card_validation(client):
    # Login as TA Jane
    resp = client.post('/api/login', json={'username': 'ta_jane', 'password': 'ta1234'})
    assert resp.status_code == 200
    # Negative hours
    resp = client.post('/api/time_cards', json={'course_id': 1, 'date': '2024-09-10', 'hours': -1})
    assert resp.status_code == 400
    # Too many hours
    resp = client.post('/api/time_cards', json={'course_id': 1, 'date': '2024-09-10', 'hours': 30})
    assert resp.status_code == 400
    # Future date
    future = '2100-01-01'
    resp = client.post('/api/time_cards', json={'course_id': 1, 'date': future, 'hours': 2})
    assert resp.status_code == 400
    # Invalid date format
    resp = client.post('/api/time_cards', json={'course_id': 1, 'date': '10-09-2024', 'hours': 2})
    assert resp.status_code == 400
