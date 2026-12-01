# VetCare — gestão de clínica veterinária

Aplicação web em Flask e SQLite para autenticação, cadastro de tutores e pets e gestão de agendamentos. O CPF fica criptografado no banco e aparece mascarado na interface.

## Executar localmente

Requer Python 3.10 ou superior.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Abra `http://127.0.0.1:5000`. Na primeira execução, o banco `instance/clinic.sqlite3` é criado e carregado pelo script `schema.sql`. São criadas chaves locais persistentes dentro de `instance/` caso as variáveis de ambiente não estejam configuradas.

Credenciais demonstrativas e requisitos funcionais: [docs/requirements.md](docs/requirements.md). Diagrama ER: [docs/er-diagram.mmd](docs/er-diagram.mmd).

## Testes

```powershell
python -m unittest discover -s tests -v
```

## Configuração para implantação

Defina `FLASK_SECRET_KEY` e `CPF_ENCRYPTION_KEY` em um gerenciador de segredos. Gere a chave de CPF com `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`; a chave Fernet deve permanecer estável e ter backup, pois perdê-la impede a descriptografia dos CPFs já armazenados. Configure `COOKIE_SECURE=1`, publique atrás de HTTPS e desative o modo de depuração. Troque as senhas demonstrativas antes de disponibilizar o sistema.

O bootstrap do banco executa `schema.sql` com as funções SQLite `encrypt_cpf`, `cpf_index` e `password_hash` registradas pela aplicação, para inserir exemplos sem gravar CPF em claro no banco. O script cria quatro tabelas e pelo menos três registros iniciais em cada uma.
