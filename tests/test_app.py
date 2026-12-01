import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from cryptography.fernet import Fernet

from app import create_app


class VetCareAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = str(Path(self.temp_dir.name) / "test.sqlite3")
        self.app = create_app(
            {
                "TESTING": True,
                "WTF_CSRF_ENABLED": False,
                "SECRET_KEY": "test-secret-key",
                "FERNET_KEY": Fernet.generate_key(),
                "DATABASE": self.database,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def login(self):
        return self.client.post(
            "/login", data={"username": "admin", "password": "admin123"}
        )

    def test_seed_has_three_rows_per_table_and_cpf_is_encrypted(self):
        with closing(sqlite3.connect(self.database)) as connection:
            table_counts = {
                table: connection.execute(
                    "SELECT COUNT(*) FROM " + table
                ).fetchone()[0]
                for table in ("users", "tutors", "pets", "appointments")
            }
            stored_cpf = connection.execute(
                "SELECT cpf_encrypted FROM tutors WHERE id = 1"
            ).fetchone()[0]
        self.assertEqual(table_counts, {
            "users": 3,
            "tutors": 3,
            "pets": 3,
            "appointments": 3,
        })
        self.assertNotIn("52998224725", stored_cpf)
        self.assertEqual(
            Fernet(self.app.config["FERNET_KEY"])
            .decrypt(stored_cpf.encode("ascii"))
            .decode("ascii"),
            "52998224725",
        )

    def test_login_rejects_bad_credentials_and_starts_expiring_session(self):
        response = self.client.post(
            "/login", data={"username": "admin", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Usu\xc3\xa1rio ou senha inv\xc3\xa1lidos", response.data)

        response = self.login()
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertTrue(session.permanent)
            self.assertEqual(session["user_id"], 1)
        self.assertEqual(
            self.app.permanent_session_lifetime.total_seconds(), 30 * 60
        )

    def test_login_accepts_valid_csrf_token(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        page = self.client.get("/login")
        match = re.search(
            r'name="csrf_token" value="([^"]+)"',
            page.get_data(as_text=True),
        )
        self.assertIsNotNone(match)

        response = self.client.post(
            "/login",
            data={
                "username": "admin",
                "password": "admin123",
                "csrf_token": match.group(1),
            },
        )
        self.assertEqual(response.status_code, 302)

    def test_dashboard_and_month_ordered_appointment_list(self):
        self.login()
        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"Administrador da Cl\xc3\xadnica", dashboard.data)

        listing = self.client.get("/appointments")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(b"Ana Souza", listing.data)
        self.assertIn(b"Nina", listing.data)
        jan_position = listing.data.index(b"2026-01-19")
        feb_position = listing.data.index(b"2026-02-05")
        mar_position = listing.data.index(b"2026-03-12")
        self.assertLess(jan_position, feb_position)
        self.assertLess(feb_position, mar_position)
        self.assertNotIn(b"52998224725", listing.data)

    def test_new_pet_is_associated_with_selected_tutor(self):
        self.login()
        response = self.client.post(
            "/pets",
            data={
                "tutor_id": "1",
                "name": "Bidu",
                "species": "Cão",
                "breed": "SRD",
                "birth_date": "2022-01-01",
                "sex": "M",
            },
        )
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as connection:
            pet = connection.execute(
                "SELECT name, tutor_id FROM pets WHERE name = 'Bidu'"
            ).fetchone()
        self.assertEqual(pet, ("Bidu", 1))

    def test_tutor_search_and_edit_are_persisted(self):
        self.login()
        response = self.client.get("/tutors?q=Ana")
        self.assertIn(b"Ana Souza", response.data)
        self.assertNotIn(b"Bruno Lima", response.data)

        response = self.client.post(
            "/tutors/1/edit",
            data={
                "full_name": "Ana Souza Atualizada",
                "email": "ana.new@example.com",
                "phone": "(11) 90000-0001",
                "address": "Rua Nova, 10",
                "cpf": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as connection:
            row = connection.execute(
                "SELECT full_name, email FROM tutors WHERE id = 1"
            ).fetchone()
        self.assertEqual(row, ("Ana Souza Atualizada", "ana.new@example.com"))

    def test_pet_requires_existing_tutor_and_appointment_date_can_be_changed(self):
        self.login()
        invalid_pet = self.client.post(
            "/pets",
            data={
                "tutor_id": "999",
                "name": "Bidu",
                "species": "Cão",
                "breed": "SRD",
                "birth_date": "2022-01-01",
                "sex": "M",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Selecione um tutor cadastrado", invalid_pet.data)

        response = self.client.post(
            "/appointments/1/edit", data={"appointment_date": "2026-04-09"}
        )
        self.assertEqual(response.status_code, 302)
        with closing(sqlite3.connect(self.database)) as connection:
            saved_date = connection.execute(
                "SELECT appointment_date FROM appointments WHERE id = 1"
            ).fetchone()[0]
        self.assertEqual(saved_date, "2026-04-09")


if __name__ == "__main__":
    unittest.main()
