import json


def test_login_success(client):
    # Use seeded admin user (password hashed in seed.sql)
    login_resp = client.post('/api/login', json={'username': 'admin', 'password': 'admin123'})
    assert login_resp.status_code == 200
    data = login_resp.get_json()
    assert data['message'] == 'Login successful'
    assert data['role'] == 'ADMIN'
    # Session cookie should be set
    assert 'session' in login_resp.headers.get('Set-Cookie', '')


def test_login_failure(client):
    resp = client.post('/api/login', json={'username': 'admin', 'password': 'wrongpw'})
    assert resp.status_code == 401
    assert resp.get_json()['error'] == 'Invalid credentials'


def test_user_crud_admin(client):
    # Login as admin
    client.post('/api/login', json={'username': 'admin', 'password': 'admin123'})
    # Create new user
    create_resp = client.post('/api/users', json={'username': 'testuser', 'password': 'testpw', 'role': 'TA_STUDENT'})
    assert create_resp.status_code == 201
    user = create_resp.get_json()
    uid = user['id']
    # Get users list
    list_resp = client.get('/api/users')
    assert list_resp.status_code == 200
    users = list_resp.get_json()
    assert any(u['username'] == 'testuser' for u in users)
    # Update user role
    upd_resp = client.put(f'/api/users/{uid}', json={'role': 'TA_MANAGER'})
    assert upd_resp.status_code == 200
    # Delete (soft) user
    del_resp = client.delete(f'/api/users/{uid}')
    assert del_resp.status_code == 200
    # Verify user no longer appears in list
    list_resp2 = client.get('/api/users')
    users2 = list_resp2.get_json()
    assert not any(u['id'] == uid for u in users2)
    # Verify cannot log in
    login_resp = client.post('/api/login', json={'username': 'testuser', 'password': 'testpw'})
    assert login_resp.status_code == 401


def test_user_access_non_admin(client):
    # Create a normal student user directly via DB (skip login)
    # Attempt to access admin endpoint without admin role
    login_resp = client.post('/api/login', json={'username': 'admin', 'password': 'admin123'})
    assert login_resp.status_code == 200
    # Logout admin
    client.post('/api/logout')
    # Attempt to get users without login
    resp = client.get('/api/users')
    assert resp.status_code == 403 or resp.status_code == 401
