# Requisitos do VetCare

## Requisitos funcionais

| ID | Requisito |
|---|---|
| RF-01 | Autenticar usuários cadastrados e informar falha com mensagem clara quando usuário/senha forem inválidos. |
| RF-02 | Encerrar a sessão por ação do usuário e expirá-la automaticamente após 30 minutos de inatividade. |
| RF-03 | Exibir no painel o nome do usuário autenticado, atalhos para os recursos e opção para sair. |
| RF-04 | Cadastrar tutores com nome, CPF, e-mail, telefone e endereço. |
| RF-05 | Pesquisar tutores por nome, e-mail, telefone ou endereço e atualizar a listagem com os resultados. |
| RF-06 | Editar dados de um tutor e persistir a alteração no banco. |
| RF-07 | Cadastrar pets associados obrigatoriamente a um tutor existente. |
| RF-08 | Cadastrar agendamentos para pets cadastrados, com data e motivo. |
| RF-09 | Listar os agendamentos em ordem de mês e data, exibindo os dados cadastrais do tutor (CPF mascarado) e do pet. |
| RF-10 | Alterar a data de um agendamento e persistir a alteração no banco. |

## Requisitos não funcionais

| ID | Requisito |
|---|---|
| RNF-01 | Armazenar CPF com criptografia autenticada Fernet; exibir apenas o CPF mascarado na interface. |
| RNF-02 | Armazenar senhas usando o hash scrypt fornecido pelo Werkzeug, nunca em texto puro. |
| RNF-03 | Proteger formulários contra CSRF, habilitar cookies HttpOnly e SameSite=Lax e usar HTTPS/cookie Secure em produção. |
| RNF-04 | Aplicar chaves estrangeiras e restrições no SQLite para manter a integridade dos relacionamentos. |
| RNF-05 | Disponibilizar script SQL de criação e carga inicial, com no mínimo três registros em cada tabela. |
| RNF-06 | Manter documentação técnica do sistema e diagrama entidade-relacionamento. |

## Regras de negócio cobertas

- Um pet sempre referencia um tutor existente.
- Um agendamento sempre referencia um pet existente.
- O CPF é normalizado para 11 dígitos, criptografado no banco e indexado por HMAC para impedir duplicidade sem guardar seu valor em claro.
- Uma alteração de CPF requer informar o novo CPF; em branco, o CPF existente é mantido.
- A sessão autenticada expira após 30 minutos.

## Dados para demonstração local

| Usuário | Senha |
|---|---|
| `admin` | `admin123` |
| `recepcao` | `recepcao123` |
| `veterinario` | `vet123` |

Troque as credenciais de demonstração e configure chaves secretas próprias antes de qualquer uso real. Este protótipo não substitui uma avaliação de segurança, as bases legais, os avisos de privacidade, os controles de acesso, os processos de retenção e os demais requisitos organizacionais necessários para conformidade com a LGPD.
