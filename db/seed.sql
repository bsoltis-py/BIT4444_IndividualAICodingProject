INSERT INTO users (username, password_hash, role) VALUES ('admin', '$2b$12$MSc4evkZ7Bz7fh7PBo8T9.1KzqAGNYnGTFpXeRyPN/D5mkFnqr2mC', 'ADMIN');
INSERT INTO users (username, password_hash, role) VALUES ('ta_john', '$2b$12$IORh/0KoJ9S0E6T.BaiUr.GOe7RuXSOglX137p6vJVVlZfAzgEGGa', 'TA_STUDENT');
INSERT INTO users (username, password_hash, role) VALUES ('ta_jane', '$2b$12$vRAuS8ZbRB2Y1cyIkV2PheGoDvfA7fM6odIt7Vd4bEZIqgdmW.Mqy', 'TA_STUDENT');
INSERT INTO courses (name, code) VALUES ('Introduction to Programming', 'CS101'), ('Data Structures', 'CS201');
INSERT INTO time_cards (user_id, course_id, date, hours, status) VALUES
    (2, 1, '2024-09-01', 3.5, 'draft'),
    (3, 2, '2024-09-02', 4.0, 'draft');
