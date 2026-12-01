PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tutors (
    id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL,
    cpf_encrypted TEXT NOT NULL,
    cpf_index TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    address TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS pets (
    id INTEGER PRIMARY KEY,
    tutor_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    species TEXT NOT NULL,
    breed TEXT NOT NULL,
    birth_date TEXT NOT NULL,
    sex TEXT NOT NULL CHECK (sex IN ('F', 'M')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tutor_id) REFERENCES tutors(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY,
    pet_id INTEGER NOT NULL,
    appointment_date TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Agendado'
        CHECK (status IN ('Agendado', 'Concluído', 'Cancelado')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (pet_id) REFERENCES pets(id) ON DELETE RESTRICT
);

INSERT OR IGNORE INTO users (id, username, full_name, password_hash) VALUES
    (1, 'admin', 'Administrador da Clínica', password_hash('admin123')),
    (2, 'recepcao', 'Equipe de Recepção', password_hash('recepcao123')),
    (3, 'veterinario', 'Médica Veterinária', password_hash('vet123'));

INSERT OR IGNORE INTO tutors
    (id, full_name, cpf_encrypted, cpf_index, email, phone, address)
VALUES
    (1, 'Ana Souza', encrypt_cpf('52998224725'), cpf_index('52998224725'),
     'ana@example.com', '(11) 99999-1001', 'Rua das Flores, 120'),
    (2, 'Bruno Lima', encrypt_cpf('11144477735'), cpf_index('11144477735'),
     'bruno@example.com', '(11) 99999-1002', 'Av. Central, 45'),
    (3, 'Carla Mendes', encrypt_cpf('12345678909'), cpf_index('12345678909'),
     'carla@example.com', '(11) 99999-1003', 'Rua do Bosque, 88');

INSERT OR IGNORE INTO pets
    (id, tutor_id, name, species, breed, birth_date, sex)
VALUES
    (1, 1, 'Nina', 'Cão', 'Golden Retriever', '2020-04-12', 'F'),
    (2, 2, 'Tico', 'Gato', 'Siamês', '2021-08-03', 'M'),
    (3, 3, 'Luna', 'Cão', 'SRD', '2019-11-21', 'F');

INSERT OR IGNORE INTO appointments
    (id, pet_id, appointment_date, reason, status)
VALUES
    (1, 1, '2026-03-12', 'Consulta de rotina', 'Agendado'),
    (2, 2, '2026-01-19', 'Vacinação', 'Agendado'),
    (3, 3, '2026-02-05', 'Avaliação clínica', 'Agendado');
