import sqlite3


EMAIL_TEMPLATES = {
    'submitted': {
        'name': 'Submitted',
        'subject': 'Time card submitted for review',
        'body': (
            'Your time card for {course_name} on {date} ({hours} hours) '
            'was submitted for review.'
        ),
    },
    'approved': {
        'name': 'Approved',
        'subject': 'Time card approved',
        'body': (
            'Your time card for {course_name} on {date} ({hours} hours) '
            'was approved.'
        ),
    },
    'rejected': {
        'name': 'Rejected',
        'subject': 'Time card returned for correction',
        'body': (
            'Your time card for {course_name} on {date} ({hours} hours) '
            'was returned to draft. Reason: {rejection_reason}'
        ),
    },
    'cancelled': {
        'name': 'Cancelled',
        'subject': 'Time card cancelled by faculty',
        'body': (
            'Your submitted time card for {course_name} on {date} '
            '({hours} hours) was cancelled by faculty.'
        ),
    },
}


def render_email_template(event_type, context):
    template = EMAIL_TEMPLATES[event_type]
    return template['subject'], template['body'].format(**context)


def record_time_card_notification(db, time_card_id, event_type, rejection_reason=''):
    cursor = db.cursor()
    placeholder = '?' if isinstance(db, sqlite3.Connection) else '%s'
    cursor.execute(
        f'''SELECT tc.user_id, tc.date, tc.hours, c.name AS course_name
            FROM time_cards tc
            JOIN courses c ON c.id = tc.course_id
            WHERE tc.id={placeholder}''',
        (time_card_id,),
    )
    card = cursor.fetchone()
    if not card:
        cursor.close()
        raise LookupError(f'Time card {time_card_id} not found for notification')

    context = {
        'course_name': card['course_name'],
        'date': card['date'],
        'hours': card['hours'],
        'rejection_reason': rejection_reason or 'No reason provided.',
    }
    subject, body = render_email_template(event_type, context)
    cursor.execute(
        f'''INSERT INTO email_log
            (recipient_user_id, time_card_id, event_type, subject, body)
            VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})''',
        (card['user_id'], time_card_id, event_type, subject, body),
    )
    cursor.execute(
        f'''INSERT INTO in_app_notifications
            (recipient_user_id, time_card_id, event_type, title, message)
            VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})''',
        (card['user_id'], time_card_id, event_type, subject, body),
    )
    db.commit()
    cursor.close()


def get_and_mark_notifications_read(db, user_id):
    cursor = db.cursor()
    placeholder = '?' if isinstance(db, sqlite3.Connection) else '%s'
    cursor.execute(
        f'''SELECT id, title, message
            FROM in_app_notifications
            WHERE recipient_user_id={placeholder} AND read_at IS NULL
            ORDER BY id''',
        (user_id,),
    )
    notifications = [dict(row) for row in cursor.fetchall()]
    if notifications:
        notification_ids = [notification['id'] for notification in notifications]
        id_placeholders = ', '.join([placeholder] * len(notification_ids))
        cursor.execute(
            f'''UPDATE in_app_notifications
                SET read_at=CURRENT_TIMESTAMP
                WHERE recipient_user_id={placeholder}
                  AND id IN ({id_placeholders}) AND read_at IS NULL''',
            (user_id, *notification_ids),
        )
        db.commit()
    cursor.close()
    return notifications
