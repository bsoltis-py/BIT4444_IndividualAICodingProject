import pytest
from flask import session

# Helper to fetch a card from DB
def get_card(db, card_id):
    cur = db.cursor()
    cur.execute('SELECT * FROM time_cards WHERE id=?', (card_id,))
    row = cur.fetchone()
    cur.close()
    return dict(row) if row else None

def test_ta_submit_own_card(client):
    # Login as TA John
    login = client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    assert login.status_code == 200
    # Create a draft card
    create = client.post('/api/time_cards', json={'course_id': 1, 'date': '2024-09-15', 'hours': 2})
    assert create.status_code == 201
    card = create.get_json()
    card_id = card['id']
    # Submit the draft
    submit = client.post(f'/api/time_cards/{card_id}/submit')
    assert submit.status_code == 200
    assert submit.get_json()['message'] == 'Time card submitted'
    # Verify DB status
    from app import get_db
    db = get_db()
    row = get_card(db, card_id)
    assert row['status'] == 'submitted'
    assert row['submitted_by'] == 2  # ta_john's user id is 2 in seed

def test_faculty_review_workflow(client):
    # Login as faculty (TA_MANAGER)
    login = client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    assert login.status_code == 200
    # Ensure there is at least one submitted card (seed provides two)
    list_resp = client.get('/api/review_time_cards')
    assert list_resp.status_code == 200
    submitted_cards = list_resp.get_json()
    assert any(c['status'] == 'submitted' for c in submitted_cards)
    # Pick first submitted card
    card_id = submitted_cards[0]['id']
    # Approve it
    approve = client.post(f'/api/time_cards/{card_id}/approve')
    assert approve.status_code == 200
    assert approve.get_json()['message'] == 'Time card approved'
    from app import get_db
    db = get_db()
    row = get_card(db, card_id)
    assert row['status'] == 'approved'
    assert row['approved_by'] == 4  # faculty user id is 4 in seed
    # Reject another submitted card (need a fresh one)
    # Create a new draft as TA Jane and submit it
    client.post('/api/logout')
    client.post('/api/login', json={'username': 'ta_jane', 'password': 'ta1234'})
    draft = client.post('/api/time_cards', json={'course_id': 2, 'date': '2024-09-16', 'hours': 3})
    card = draft.get_json()
    cid = card['id']
    client.post(f'/api/time_cards/{cid}/submit')
    # Faculty rejects it
    client.post('/api/logout')
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    reject = client.post(f'/api/time_cards/{cid}/reject', json={'rejection_reason': 'Incorrect hours'})
    assert reject.status_code == 200
    row = get_card(get_db(), cid)
    assert row['status'] == 'draft'
    assert row['rejected_by'] == 4
    assert row['rejection_reason'] == 'Incorrect hours'
    # Faculty cancels a submitted card
    # Submit another card first
    client.post('/api/logout')
    client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    draft2 = client.post('/api/time_cards', json={'course_id': 1, 'date': '2024-09-17', 'hours': 2})
    cid2 = draft2.get_json()['id']
    client.post(f'/api/time_cards/{cid2}/submit')
    client.post('/api/logout')
    client.post('/api/login', json={'username': 'faculty', 'password': 'faculty123'})
    cancel = client.post(f'/api/time_cards/{cid2}/cancel_review')
    assert cancel.status_code == 200
    row = get_card(get_db(), cid2)
    assert row['status'] == 'cancelled'
    assert row['cancelled_by'] == 4

def test_ta_cannot_approve_or_reject(client):
    # Login as TA Jane
    login = client.post('/api/login', json={'username': 'ta_jane', 'password': 'ta1234'})
    assert login.status_code == 200
    # Attempt to approve a submitted card (should be forbidden)
    # First create and submit a card as TA John for the test
    client.post('/api/logout')
    client.post('/api/login', json={'username': 'ta_john', 'password': 'ta1234'})
    draft = client.post('/api/time_cards', json={'course_id': 1, 'date': '2024-09-18', 'hours': 1})
    cid = draft.get_json()['id']
    client.post(f'/api/time_cards/{cid}/submit')
    client.post('/api/logout')
    client.post('/api/login', json={'username': 'ta_jane', 'password': 'ta1234'})
    approve = client.post(f'/api/time_cards/{cid}/approve')
    assert approve.status_code == 403
    reject = client.post(f'/api/time_cards/{cid}/reject', json={'rejection_reason': 'test'})
    assert reject.status_code == 403
    cancel = client.post(f'/api/time_cards/{cid}/cancel_review')
    assert cancel.status_code == 403
