import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from datetime import date, timedelta
from functools import wraps
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from flask import (
    Flask,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import check_password_hash, generate_password_hash


ROOT = Path(__file__).resolve().parent
CPF_PATTERN = re.compile(r"^\d{11}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
csrf = CSRFProtect()


def _read_or_create_secret(name: str, filename: str, generator) -> str:
    value = os.environ.get(name)
    if value:
        return value

    secret_path = ROOT / "instance" / filename
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    if secret_path.exists():
        return secret_path.read_text(encoding="utf-8").strip()

    value = generator()
    secret_path.write_text(value, encoding="utf-8")
    if os.name != "nt":
        secret_path.chmod(0o600)
    return value


def _cpf_index_key(encryption_key: bytes) -> bytes:
    return hashlib.sha256(encryption_key + b"clinic-cpf-index").digest()


def _encrypt_cpf(fernet: Fernet, cpf: str) -> str:
    return fernet.encrypt(cpf.encode("ascii")).decode("ascii")


def _make_cpf_index(key: bytes, cpf: str) -> str:
    return hmac.new(key, cpf.encode("ascii"), hashlib.sha256).hexdigest()


def _connect_database(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = _connect_database(current_app.config["DATABASE"])
    return g.db


def close_db(_error=None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def initialize_database(app: Flask) -> None:
    db_path = Path(app.config["DATABASE"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    fernet = Fernet(app.config["FERNET_KEY"])
    index_key = app.config["CPF_INDEX_KEY"]

    connection = _connect_database(str(db_path))
    connection.create_function(
        "encrypt_cpf", 1, lambda cpf: _encrypt_cpf(fernet, cpf)
    )
    connection.create_function(
        "cpf_index", 1, lambda cpf: _make_cpf_index(index_key, cpf)
    )
    connection.create_function(
        "password_hash", 1, generate_password_hash
    )
    try:
        connection.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
    finally:
        connection.close()


def create_app(test_config=None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        DATABASE=str(Path(app.instance_path) / "clinic.sqlite3"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        WTF_CSRF_TIME_LIMIT=3600,
        AUTO_INIT_DB=True,
    )
    if test_config:
        app.config.update(test_config)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _read_or_create_secret(
            "FLASK_SECRET_KEY",
            "flask_secret",
            lambda: secrets.token_urlsafe(48),
        )
    if not app.config.get("FERNET_KEY"):
        app.config["FERNET_KEY"] = os.environ.get("CPF_ENCRYPTION_KEY")
    if not app.config["FERNET_KEY"]:
        key_path = ROOT / "instance" / "cpf_fernet_key"
        key_path.parent.mkdir(parents=True, exist_ok=True)
        if key_path.exists():
            app.config["FERNET_KEY"] = key_path.read_text(
                encoding="utf-8"
            ).strip()
        else:
            app.config["FERNET_KEY"] = Fernet.generate_key().decode("ascii")
            key_path.write_text(app.config["FERNET_KEY"], encoding="utf-8")
            if os.name != "nt":
                key_path.chmod(0o600)
    app.config["FERNET_KEY"] = (
        app.config["FERNET_KEY"].encode("ascii")
        if isinstance(app.config["FERNET_KEY"], str)
        else app.config["FERNET_KEY"]
    )
    app.config["CPF_INDEX_KEY"] = _cpf_index_key(app.config["FERNET_KEY"])

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    csrf.init_app(app)
    app.teardown_appcontext(close_db)
    app.jinja_env.globals["today"] = date.today

    if app.config["AUTO_INIT_DB"]:
        initialize_database(app)

    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        g.user = None
        if user_id is not None:
            g.user = get_db().execute(
                "SELECT id, username, full_name FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if g.user is None:
                session.clear()

    @app.context_processor
    def provide_navigation_counts():
        if getattr(g, "user", None) is None:
            return {}
        db = get_db()
        return {
            "nav_counts": {
                "tutors": db.execute("SELECT COUNT(*) FROM tutors").fetchone()[0],
                "pets": db.execute("SELECT COUNT(*) FROM pets").fetchone()[0],
                "appointments": db.execute(
                    "SELECT COUNT(*) FROM appointments WHERE status = 'Agendado'"
                ).fetchone()[0],
            }
        }

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if g.user is not None:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = get_db().execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            if user is None or not check_password_hash(
                user["password_hash"], password
            ):
                flash("Usuário ou senha inválidos. Tente novamente.", "error")
            else:
                session.clear()
                session["user_id"] = user["id"]
                session.permanent = True
                return redirect(url_for("dashboard"))
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        flash("Você saiu do sistema.", "success")
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def dashboard():
        db = get_db()
        upcoming = db.execute(
            """
            SELECT a.id, a.appointment_date, a.reason, p.name AS pet_name,
                   t.full_name AS tutor_name
            FROM appointments a
            JOIN pets p ON p.id = a.pet_id
            JOIN tutors t ON t.id = p.tutor_id
            WHERE a.status = 'Agendado' AND a.appointment_date >= ?
            ORDER BY a.appointment_date
            LIMIT 5
            """,
            (date.today().isoformat(),),
        ).fetchall()
        return render_template("dashboard.html", upcoming=upcoming)

    @app.route("/tutors", methods=("GET", "POST"))
    @login_required
    def tutors():
        if request.method == "POST":
            return redirect(url_for("tutors", q=request.form.get("q", "").strip()))
        query = request.args.get("q", "").strip()
        db = get_db()
        if query:
            like_query = "%" + query + "%"
            rows = db.execute(
                """
                SELECT * FROM tutors
                WHERE full_name LIKE ? COLLATE NOCASE
                   OR email LIKE ? COLLATE NOCASE
                   OR phone LIKE ? COLLATE NOCASE
                   OR address LIKE ? COLLATE NOCASE
                ORDER BY full_name COLLATE NOCASE
                """,
                (like_query, like_query, like_query, like_query),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM tutors ORDER BY full_name COLLATE NOCASE"
            ).fetchall()
        return render_template(
            "tutors.html",
            tutors=[_tutor_for_display(row, app.config["FERNET_KEY"]) for row in rows],
            query=query,
        )

    @app.route("/tutors/new", methods=("GET", "POST"))
    @login_required
    def tutor_new():
        if request.method == "POST":
            data, error = _validate_tutor_form(request.form)
            if error:
                flash(error, "error")
            else:
                db = get_db()
                try:
                    db.execute(
                        """
                        INSERT INTO tutors
                            (full_name, cpf_encrypted, cpf_index, email, phone, address)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            data["full_name"],
                            _encrypt_cpf(Fernet(app.config["FERNET_KEY"]), data["cpf"]),
                            _make_cpf_index(app.config["CPF_INDEX_KEY"], data["cpf"]),
                            data["email"],
                            data["phone"],
                            data["address"],
                        ),
                    )
                    db.commit()
                except sqlite3.IntegrityError:
                    flash("Já existe um tutor cadastrado com este CPF.", "error")
                else:
                    flash("Tutor cadastrado com sucesso.", "success")
                    return redirect(url_for("tutors"))
        return render_template("tutor_form.html", tutor=None, title="Novo tutor")

    @app.route("/tutors/<int:tutor_id>/edit", methods=("GET", "POST"))
    @login_required
    def tutor_edit(tutor_id):
        db = get_db()
        tutor = db.execute("SELECT * FROM tutors WHERE id = ?", (tutor_id,)).fetchone()
        if tutor is None:
            abort(404)
        if request.method == "POST":
            data, error = _validate_tutor_form(request.form, require_cpf=False)
            if error:
                flash(error, "error")
            else:
                cpf = data["cpf"] or None
                try:
                    if cpf:
                        db.execute(
                            """
                            UPDATE tutors SET full_name = ?, cpf_encrypted = ?,
                                cpf_index = ?, email = ?, phone = ?, address = ?
                            WHERE id = ?
                            """,
                            (
                                data["full_name"],
                                _encrypt_cpf(Fernet(app.config["FERNET_KEY"]), cpf),
                                _make_cpf_index(app.config["CPF_INDEX_KEY"], cpf),
                                data["email"],
                                data["phone"],
                                data["address"],
                                tutor_id,
                            ),
                        )
                    else:
                        db.execute(
                            """
                            UPDATE tutors SET full_name = ?, email = ?, phone = ?,
                                address = ? WHERE id = ?
                            """,
                            (
                                data["full_name"],
                                data["email"],
                                data["phone"],
                                data["address"],
                                tutor_id,
                            ),
                        )
                    db.commit()
                except sqlite3.IntegrityError:
                    flash("Já existe um tutor cadastrado com este CPF.", "error")
                else:
                    flash("Dados do tutor atualizados.", "success")
                    return redirect(url_for("tutors"))
        display_tutor = dict(tutor)
        display_tutor["cpf_masked"] = _mask_cpf(
            _decrypt_cpf(app.config["FERNET_KEY"], tutor["cpf_encrypted"])
        )
        return render_template(
            "tutor_form.html", tutor=display_tutor, title="Editar tutor"
        )

    @app.route("/pets", methods=("GET", "POST"))
    @login_required
    def pets():
        db = get_db()
        if request.method == "POST":
            tutor_id = request.form.get("tutor_id", type=int)
            name = request.form.get("name", "").strip()
            species = request.form.get("species", "").strip()
            breed = request.form.get("breed", "").strip()
            birth_date = request.form.get("birth_date", "").strip()
            sex = request.form.get("sex", "").strip()
            if not all((tutor_id, name, species, breed, birth_date)) or sex not in (
                "F",
                "M",
            ):
                flash("Preencha todos os campos do pet corretamente.", "error")
            elif not _is_valid_date(birth_date):
                flash("Informe uma data de nascimento válida.", "error")
            elif db.execute(
                "SELECT 1 FROM tutors WHERE id = ?", (tutor_id,)
            ).fetchone() is None:
                flash("Selecione um tutor cadastrado.", "error")
            else:
                db.execute(
                    """
                    INSERT INTO pets (tutor_id, name, species, breed, birth_date, sex)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (tutor_id, name, species, breed, birth_date, sex),
                )
                db.commit()
                flash("Pet cadastrado e associado ao tutor.", "success")
                return redirect(url_for("pets"))

        pet_rows = db.execute(
            """
            SELECT p.*, t.full_name AS tutor_name
            FROM pets p JOIN tutors t ON t.id = p.tutor_id
            ORDER BY p.name COLLATE NOCASE
            """
        ).fetchall()
        tutor_rows = db.execute(
            "SELECT id, full_name FROM tutors ORDER BY full_name COLLATE NOCASE"
        ).fetchall()
        return render_template("pets.html", pets=pet_rows, tutors=tutor_rows)

    @app.route("/appointments", methods=("GET", "POST"))
    @login_required
    def appointments():
        db = get_db()
        if request.method == "POST":
            pet_id = request.form.get("pet_id", type=int)
            appointment_date = request.form.get("appointment_date", "").strip()
            reason = request.form.get("reason", "").strip()
            if not pet_id or not reason or not _is_valid_date(appointment_date):
                flash("Preencha os dados do agendamento corretamente.", "error")
            elif db.execute(
                "SELECT 1 FROM pets WHERE id = ?", (pet_id,)
            ).fetchone() is None:
                flash("Selecione um pet cadastrado.", "error")
            else:
                db.execute(
                    """
                    INSERT INTO appointments (pet_id, appointment_date, reason)
                    VALUES (?, ?, ?)
                    """,
                    (pet_id, appointment_date, reason),
                )
                db.commit()
                flash("Agendamento cadastrado.", "success")
                return redirect(url_for("appointments"))

        rows = db.execute(
            """
            SELECT a.id AS appointment_id, a.appointment_date, a.reason, a.status,
                   p.id AS pet_id, p.name AS pet_name, p.species AS pet_species,
                   p.breed AS pet_breed, p.birth_date AS pet_birth_date,
                   p.sex AS pet_sex,
                   t.id AS tutor_id, t.full_name AS tutor_name,
                   t.cpf_encrypted AS tutor_cpf_encrypted, t.email AS tutor_email,
                   t.phone AS tutor_phone, t.address AS tutor_address
            FROM appointments a
            JOIN pets p ON p.id = a.pet_id
            JOIN tutors t ON t.id = p.tutor_id
            ORDER BY strftime('%m', a.appointment_date),
                     a.appointment_date, a.id
            """
        ).fetchall()
        appointments_with_cpf = []
        for row in rows:
            item = dict(row)
            cpf = _decrypt_cpf(
                app.config["FERNET_KEY"], item.pop("tutor_cpf_encrypted")
            )
            item["tutor_cpf_masked"] = _mask_cpf(cpf)
            appointments_with_cpf.append(item)
        pets_rows = db.execute(
            """
            SELECT p.id, p.name, t.full_name AS tutor_name
            FROM pets p JOIN tutors t ON t.id = p.tutor_id
            ORDER BY p.name COLLATE NOCASE
            """
        ).fetchall()
        return render_template(
            "appointments.html",
            appointments=appointments_with_cpf,
            pets=pets_rows,
        )

    @app.route("/appointments/<int:appointment_id>/edit", methods=("GET", "POST"))
    @login_required
    def appointment_edit(appointment_id):
        db = get_db()
        appointment = db.execute(
            """
            SELECT a.*, p.name AS pet_name, t.full_name AS tutor_name
            FROM appointments a
            JOIN pets p ON p.id = a.pet_id
            JOIN tutors t ON t.id = p.tutor_id
            WHERE a.id = ?
            """,
            (appointment_id,),
        ).fetchone()
        if appointment is None:
            abort(404)
        if request.method == "POST":
            appointment_date = request.form.get("appointment_date", "").strip()
            if not _is_valid_date(appointment_date):
                flash("Informe uma data válida para o agendamento.", "error")
            else:
                db.execute(
                    "UPDATE appointments SET appointment_date = ? WHERE id = ?",
                    (appointment_date, appointment_id),
                )
                db.commit()
                flash("Data do agendamento atualizada.", "success")
                return redirect(url_for("appointments"))
        return render_template("appointment_edit.html", appointment=appointment)

    return app


def login_required(view):
    @wraps(view)
    def wrapped_view(**kwargs):
        if getattr(g, "user", None) is None:
            return redirect(url_for("login"))
        return view(**kwargs)

    return wrapped_view


def _validate_tutor_form(form, require_cpf=True):
    data = {
        "full_name": form.get("full_name", "").strip(),
        "cpf": re.sub(r"\D", "", form.get("cpf", "")),
        "email": form.get("email", "").strip(),
        "phone": form.get("phone", "").strip(),
        "address": form.get("address", "").strip(),
    }
    if not all((data["full_name"], data["email"], data["phone"], data["address"])):
        return data, "Preencha nome, e-mail, telefone e endereço."
    if (require_cpf or data["cpf"]) and not CPF_PATTERN.fullmatch(data["cpf"]):
        return data, "O CPF deve conter exatamente 11 números."
    return data, None


def _is_valid_date(value: str) -> bool:
    if not DATE_PATTERN.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _decrypt_cpf(key: bytes, encrypted: str) -> str:
    try:
        return Fernet(key).decrypt(encrypted.encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeDecodeError) as error:
        raise RuntimeError(
            "Não foi possível descriptografar o CPF. Verifique a chave CPF_ENCRYPTION_KEY."
        ) from error


def _mask_cpf(cpf: str) -> str:
    return "***.***.***-" + cpf[-2:]


def _tutor_for_display(row, key: bytes):
    tutor = dict(row)
    tutor["cpf_masked"] = _mask_cpf(_decrypt_cpf(key, tutor["cpf_encrypted"]))
    return tutor


def main():
    app = create_app()
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")


if __name__ == "__main__":
    main()
