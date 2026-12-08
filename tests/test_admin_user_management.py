import bcrypt

import app.views as views


def _login_admin(client):
    return client.post(
        '/login', data={'username': 'admin', 'password': 'admin123'}
    )


def _user_id(username):
    db = views.get_db()
    cur = db.cursor()
    cur.execute('SELECT id FROM users WHERE username=?', (username,))
    row = cur.fetchone()
    cur.close()
    return row['id']


def test_admin_can_create_user_from_user_management_page(client):
    _login_admin(client)
    page = client.get('/admin')
    assert page.status_code == 200
    assert b'name="username"' in page.data
    assert b'name="password"' in page.data
    assert b'TA_MANAGER' in page.data

    response = client.post('/admin/users', data={
        'username': 'page_created_user',
        'password': 'new-password',
        'role': 'TA_MANAGER',
    })
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/admin')
    page = client.get('/admin', follow_redirects=True)
    assert b'User created.' in page.data
    assert b'page_created_user' in page.data

    db = views.get_db()
    cur = db.cursor()
    cur.execute(
        'SELECT password_hash, role FROM users WHERE username=?',
        ('page_created_user',),
    )
    user = cur.fetchone()
    cur.close()
    assert user['role'] == 'TA_MANAGER'
    assert bcrypt.checkpw(
        b'new-password', user['password_hash'].encode('utf-8')
    )


def test_admin_can_edit_username_role_and_optional_password(client):
    _login_admin(client)
    client.post('/admin/users', data={
        'username': 'page_edit_before',
        'password': 'old-password',
        'role': 'TA_STUDENT',
    })
    user_id = _user_id('page_edit_before')

    response = client.post(f'/admin/users/{user_id}/edit', data={
        'username': 'page_edit_after',
        'password': 'updated-password',
        'role': 'TA_MANAGER',
    })
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/admin')
    page = client.get('/admin', follow_redirects=True)
    assert b'User updated.' in page.data
    assert b'page_edit_after' in page.data

    db = views.get_db()
    cur = db.cursor()
    cur.execute(
        'SELECT password_hash, role FROM users WHERE id=?', (user_id,)
    )
    user = cur.fetchone()
    cur.close()
    assert user['role'] == 'TA_MANAGER'
    assert bcrypt.checkpw(
        b'updated-password', user['password_hash'].encode('utf-8')
    )


def test_admin_can_soft_delete_users_but_not_themselves(client):
    _login_admin(client)
    client.post('/admin/users', data={
        'username': 'page_delete_user',
        'password': 'delete-password',
        'role': 'TA_STUDENT',
    })
    user_id = _user_id('page_delete_user')

    response = client.post(f'/admin/users/{user_id}/delete')
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/admin')
    page = client.get('/admin', follow_redirects=True)
    assert b'User deleted.' in page.data
    assert b'page_delete_user' not in page.data

    db = views.get_db()
    cur = db.cursor()
    cur.execute('SELECT deleted_at FROM users WHERE id=?', (user_id,))
    assert cur.fetchone()['deleted_at'] is not None
    cur.close()

    admin_id = _user_id('admin')
    response = client.post(
        f'/admin/users/{admin_id}/delete', follow_redirects=True
    )
    assert response.status_code == 200
    assert b'You cannot delete your own account.' in response.data
    cur = db.cursor()
    cur.execute('SELECT deleted_at FROM users WHERE id=?', (admin_id,))
    assert cur.fetchone()['deleted_at'] is None
    cur.close()


def test_admin_user_forms_show_validation_errors(client):
    _login_admin(client)
    invalid_forms = [
        ({'username': '', 'password': 'password', 'role': 'TA_STUDENT'},
         'Username and password are required.'),
        ({'username': 'blank_password', 'password': '  ', 'role': 'TA_STUDENT'},
         'Username and password are required.'),
        ({'username': 'invalid_page_role', 'password': 'password', 'role': 'OWNER'},
         'Choose a valid user role.'),
    ]
    for form, message in invalid_forms:
        response = client.post('/admin/users', data=form)
        assert response.status_code == 302
        assert not response.is_json
        page = client.get('/admin', follow_redirects=True)
        assert message.encode() in page.data

    client.post('/admin/users', data={
        'username': 'page_duplicate_user',
        'password': 'password',
        'role': 'TA_STUDENT',
    })
    duplicate = client.post('/admin/users', data={
        'username': 'page_duplicate_user',
        'password': 'another-password',
        'role': 'TA_STUDENT',
    })
    assert duplicate.status_code == 302
    assert b'That username already exists.' in client.get(
        '/admin', follow_redirects=True
    ).data

    user_id = _user_id('page_duplicate_user')
    invalid_edit = client.post(
        f'/admin/users/{user_id}/edit',
        data={'username': 'page_duplicate_user', 'role': 'INVALID'},
    )
    assert invalid_edit.status_code == 302
    assert b'Choose a valid user role.' in client.get(
        '/admin', follow_redirects=True
    ).data

    client.post('/admin/users', data={
        'username': 'page_duplicate_target',
        'password': 'password',
        'role': 'TA_STUDENT',
    })
    target_id = _user_id('page_duplicate_target')
    duplicate_edit = client.post(
        f'/admin/users/{target_id}/edit',
        data={'username': 'page_duplicate_user', 'role': 'TA_STUDENT'},
    )
    assert duplicate_edit.status_code == 302
    assert b'That username already exists.' in client.get(
        '/admin', follow_redirects=True
    ).data


def test_non_admin_cannot_use_user_management_actions(client):
    _login_admin(client)
    client.post('/admin/users', data={
        'username': 'page_non_admin',
        'password': 'student-password',
        'role': 'TA_STUDENT',
    })
    user_id = _user_id('page_non_admin')
    client.post('/logout')
    client.post('/login', data={
        'username': 'page_non_admin',
        'password': 'student-password',
    })

    page = client.get('/admin', follow_redirects=True)
    assert b'Administrator access required.' in page.data
    responses = [
        client.post('/admin/users', data={
            'username': 'blocked_page_user',
            'password': 'password',
            'role': 'TA_STUDENT',
        }),
        client.post(f'/admin/users/{user_id}/edit', data={
            'username': 'page_non_admin',
            'role': 'TA_MANAGER',
        }),
        client.post(f'/admin/users/{user_id}/delete'),
    ]
    for response in responses:
        assert response.status_code == 302
        assert not response.is_json
        page = client.get('/admin', follow_redirects=True)
        assert b'Administrator access required.' in page.data

    db = views.get_db()
    cur = db.cursor()
    cur.execute(
        'SELECT username, role, deleted_at FROM users WHERE id=?', (user_id,)
    )
    user = cur.fetchone()
    cur.close()
    assert user['username'] == 'page_non_admin'
    assert user['role'] == 'TA_STUDENT'
    assert user['deleted_at'] is None
