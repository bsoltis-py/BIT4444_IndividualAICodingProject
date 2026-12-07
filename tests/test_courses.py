import json

def login_admin(client):
    client.post('/api/login', json={'username': 'admin', 'password': 'admin123'})

def test_course_crud_and_validation(client):
    login_admin(client)
    # Create a valid course
    resp = client.post('/api/courses', json={'name': 'Algorithms', 'code': 'CS301'})
    assert resp.status_code == 201
    data = resp.get_json()
    course_id = data['id']
    assert data['name'] == 'Algorithms'
    assert data['code'] == 'CS301'
    # Duplicate code should fail
    dup_resp = client.post('/api/courses', json={'name': 'Algo2', 'code': 'CS301'})
    assert dup_resp.status_code == 400
    # Missing fields should fail
    miss_resp = client.post('/api/courses', json={'name': '' , 'code': ''})
    assert miss_resp.status_code == 400
    # List courses includes the new one
    list_resp = client.get('/api/courses')
    assert list_resp.status_code == 200
    courses = list_resp.get_json()
    assert any(c['id'] == course_id for c in courses)
    # Update the course
    upd_resp = client.put(f'/api/courses/{course_id}', json={'name': 'Advanced Algorithms', 'code': 'CS302'})
    assert upd_resp.status_code == 200
    # Verify update
    get_resp = client.get(f'/api/courses/{course_id}')
    assert get_resp.status_code == 200
    course = get_resp.get_json()
    assert course['name'] == 'Advanced Algorithms'
    assert course['code'] == 'CS302'
    # Delete (soft) the course
    del_resp = client.delete(f'/api/courses/{course_id}')
    assert del_resp.status_code == 200
    # Verify it no longer appears in list
    list_resp2 = client.get('/api/courses')
    ids = [c['id'] for c in list_resp2.get_json()]
    assert course_id not in ids
