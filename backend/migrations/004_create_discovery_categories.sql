CREATE TABLE discovery_categories (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(80) NOT NULL UNIQUE,
    title VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    icon_key VARCHAR(50) NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO discovery_categories
    (slug, title, description, icon_key, sort_order)
VALUES
    ('getting-started', 'Getting Started', 'Settle in and build a strong foundation.', 'sprout', 1),
    ('money-banking', 'Money & Banking', 'Banking, credit, budgeting and taxes.', 'credit-card', 2),
    ('healthcare', 'Healthcare', 'Find care, understand insurance and stay well.', 'heart-pulse', 3),
    ('education', 'Education', 'Schools, college and training.', 'graduation-cap', 4),
    ('work-career', 'Work & Career', 'Job search, work rights and career growth.', 'briefcase', 5),
    ('immigration', 'Immigration', 'Visas, status, green cards and citizenship.', 'passport', 6),
    ('housing', 'Housing', 'Find, rent and maintain a home.', 'house', 7),
    ('transportation', 'Transportation', 'Get around and explore your options.', 'bus', 8),
    ('daily-life', 'Daily Life', 'Phone, internet, mail and everyday essentials.', 'shopping-cart', 9),
    ('culture-community', 'Culture & Community', 'Adjust, belong and stay connected.', 'people', 10);