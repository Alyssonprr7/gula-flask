"""ReceitaForm. Dono: P4.

Um único formulário serve para criar e editar receitas. As opções de categoria
vêm do banco (preenchidas no __init__) e as de dificuldade de
app.models.DIFFICULTIES.
"""
import unicodedata

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    StopValidation,
)

from app.models import DIFFICULTIES, Categoria

EXTENSOES_IMAGEM = ["jpg", "jpeg", "png", "webp"]

# Tags que os filtros do catálogo (P3) e os rótulos da página da receita (P5)
# já conhecem. Se o usuário digitar o rótulo em português ("Forno", "Sem álcool"),
# o form converte para o slug ("oven", "sem-alcool") para o filtro funcionar.
TAGS_CONHECIDAS = {
    "oven": "Forno",
    "stove": "Fogão",
    "fried": "Frito",
    "raw": "Cru",
    "vegan": "Vegano",
    "cold": "Gelados",
    "citrico": "Cítricos",
    "classico": "Clássicos",
    "sem-alcool": "Sem álcool",
}


def _sem_acentos(texto):
    normalizado = unicodedata.normalize("NFD", texto)
    return "".join(c for c in normalizado if unicodedata.category(c) != "Mn").casefold()


_ROTULO_PARA_SLUG = {_sem_acentos(rotulo): slug for slug, rotulo in TAGS_CONHECIDAS.items()}
# variações comuns (singular / feminino)
_ROTULO_PARA_SLUG.update({
    "vegana": "vegan",
    "gelado": "cold",
    "gelada": "cold",
    "citrico": "citrico",
    "citrica": "citrico",
    "classico": "classico",
    "classica": "classico",
    "frita": "fried",
    "crua": "raw",
})


def _strip(valor):
    return valor.strip() if isinstance(valor, str) else valor


def _linhas_limpas(valor):
    """Ingredientes: um por linha, sem espaços sobrando nem linhas vazias."""
    if not isinstance(valor, str):
        return valor
    return "\n".join(linha.strip() for linha in valor.splitlines() if linha.strip())


def _normaliza_tags(valor):
    """'Forno, vegano , Air Fryer' -> 'oven,vegan,air-fryer' (sem repetir)."""
    if not isinstance(valor, str):
        return valor
    tags = []
    for item in valor.split(","):
        tag = " ".join(item.split()).casefold()
        if not tag:
            continue
        tag = _ROTULO_PARA_SLUG.get(_sem_acentos(tag), tag).replace(" ", "-")
        if tag not in tags:
            tags.append(tag)
    return ",".join(tags)


class MinutosField(IntegerField):
    """IntegerField com a mensagem de número inválido em português.

    Se o texto não é um número, mostra só esta mensagem (sem repetir a do
    NumberRange logo abaixo).
    """

    def process_formdata(self, valuelist):
        try:
            super().process_formdata(valuelist)
        except ValueError as erro:
            raise ValueError("Informe o tempo usando apenas números (em minutos).") from erro

    def pre_validate(self, form):
        if self.process_errors:
            raise StopValidation()


class ReceitaForm(FlaskForm):
    titulo = StringField(
        "Título",
        filters=[_strip],
        validators=[
            DataRequired(message="Dê um título para a receita."),
            Length(min=3, max=150, message="O título deve ter entre 3 e 150 caracteres."),
        ],
    )
    descricao = TextAreaField(
        "Descrição",
        filters=[_strip],
        validators=[
            DataRequired(message="Escreva uma descrição curta da receita."),
            Length(min=10, max=500, message="A descrição deve ter entre 10 e 500 caracteres."),
        ],
    )
    ingredientes = TextAreaField(
        "Ingredientes (um por linha)",
        filters=[_linhas_limpas],
        validators=[DataRequired(message="Informe pelo menos um ingrediente.")],
    )
    modo_preparo = TextAreaField(
        "Modo de preparo (um passo por linha)",
        filters=[_strip],
        validators=[
            DataRequired(message="Descreva o modo de preparo."),
            Length(min=10, message="O modo de preparo deve ter pelo menos 10 caracteres."),
        ],
    )
    tempo_min = MinutosField(
        "Tempo de preparo (minutos)",
        validators=[
            InputRequired(message="Informe o tempo de preparo em minutos."),
            NumberRange(min=1, max=1440, message="O tempo deve ficar entre 1 e 1440 minutos."),
        ],
    )
    dificuldade = SelectField(
        "Dificuldade",
        choices=[(d, d.capitalize()) for d in DIFFICULTIES],
        validators=[DataRequired(message="Escolha a dificuldade.")],
    )
    categoria_id = SelectField(
        "Categoria",
        coerce=int,
        validators=[InputRequired(message="Escolha a categoria.")],
    )
    tags = StringField(
        "Tags",
        filters=[_normaliza_tags],
        validators=[Optional(), Length(max=255, message="Use no máximo 255 caracteres nas tags.")],
    )
    imagem = FileField(
        "Foto do prato",
        validators=[
            FileAllowed(EXTENSOES_IMAGEM, message="Envie uma imagem JPG, PNG ou WEBP."),
        ],
    )
    remover_imagem = BooleanField("Remover a foto atual")
    submit = SubmitField("Salvar receita")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Categorias vêm do banco: uma categoria nova aparece aqui sem mudar o código.
        self.categoria_id.choices = [
            (c.id, c.nome) for c in Categoria.query.order_by(Categoria.id).all()
        ]
