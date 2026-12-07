INSERT INTO users (username, password_hash, role) VALUES ('admin', '$2b$12$MSc4evkZ7Bz7fh7PBo8T9.1KzqAGNYnGTFpXeRyPN/D5mkFnqr2mC', 'ADMIN');
INSERT INTO users (username, password_hash, role) VALUES ('ta_john', '$2b$12$examplehashforjohn', 'TA_STUDENT');
INSERT INTO users (username, password_hash, role) VALUES ('ta_jane', '$2b$12$examplehashforjane', 'TA_STUDENT');
INSERT INTO courses (name, code) VALUES ('Introduction to Programming', 'CS101'), ('Data Structures', 'CS201');
INSERT INTO time_cards (user_id, course_id, date, hours, status) VALUES
    (2, 1, '2024-09-01', 3.5, 'draft'),
    (3, 2, '2024-09-02', 4.0, 'draft');
