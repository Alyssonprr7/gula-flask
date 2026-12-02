"""LoginForm e CadastroForm. Dono: P2."""
from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, ValidationError

from app.models import Usuario


def _strip_text(value):
    return value.strip() if isinstance(value, str) else value


def _normaliza_email(value):
    return value.strip().lower() if isinstance(value, str) else value


class CadastroForm(FlaskForm):
    nome = StringField(
        "Nome",
        filters=[_strip_text],
        validators=[
            DataRequired(message="Informe seu nome."),
            Length(max=100, message="O nome deve ter no máximo 100 caracteres."),
        ],
        render_kw={"placeholder": "Ex.: Maria Silva", "autocomplete": "name"},
    )
    email = StringField(
        "E-mail",
        filters=[_normaliza_email],
        validators=[
            DataRequired(message="Informe seu e-mail."),
            Email(message="Informe um e-mail válido."),
            Length(max=120, message="O e-mail deve ter no máximo 120 caracteres."),
        ],
        render_kw={"placeholder": "voce@exemplo.com", "autocomplete": "email"},
    )
    senha = PasswordField(
        "Senha",
        validators=[
            DataRequired(message="Crie uma senha."),
            Length(min=6, max=128, message="A senha deve ter entre 6 e 128 caracteres."),
        ],
        render_kw={"placeholder": "Mínimo de 6 caracteres", "autocomplete": "new-password"},
    )
    confirmar_senha = PasswordField(
        "Confirmar senha",
        validators=[
            DataRequired(message="Repita a senha."),
            EqualTo("senha", message="As senhas não conferem."),
        ],
        render_kw={"placeholder": "Digite a senha novamente", "autocomplete": "new-password"},
    )
    enviar = SubmitField("Criar conta")

    def validate_email(self, field):
        """Validador inline: o WTForms chama métodos validate_<campo> sozinho."""
        if Usuario.query.filter_by(email=field.data).first():
            raise ValidationError("Este e-mail já está cadastrado.")


class LoginForm(FlaskForm):
    email = StringField(
        "E-mail",
        filters=[_normaliza_email],
        validators=[DataRequired(message="Informe seu e-mail.")],
        render_kw={"placeholder": "voce@exemplo.com", "autocomplete": "email"},
    )
    senha = PasswordField(
        "Senha",
        validators=[DataRequired(message="Informe sua senha.")],
        render_kw={"placeholder": "Sua senha", "autocomplete": "current-password"},
    )
    enviar = SubmitField("Entrar")
