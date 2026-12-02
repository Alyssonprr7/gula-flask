"""Criar, editar e excluir receitas. Dono: P4."""
import os
import uuid

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from app import db
from app.models import Receita
from app.receitas.forms import EXTENSOES_IMAGEM, TAGS_CONHECIDAS, ReceitaForm

bp = Blueprint("receitas", __name__)

# Fotos enviadas ficam em static/uploads/ e no banco vai o caminho relativo a
# static/ (ex.: "uploads/3f2c....jpg"), igual às fotos do seed ("img/recipes/...").
PREFIXO_UPLOAD = "uploads/"


# ---------------------------------------------------------------- auxiliares


def _arquivo_enviado(form):
    """Devolve o arquivo do campo imagem, ou None se nenhum foi escolhido."""
    arquivo = form.imagem.data
    if isinstance(arquivo, FileStorage) and arquivo.filename:
        return arquivo
    return None


def _salvar_imagem(arquivo):
    """Salva a foto com um nome único (uuid) e devolve o caminho para o banco."""
    nome_seguro = secure_filename(arquivo.filename)
    extensao = os.path.splitext(nome_seguro)[1].lower().lstrip(".")
    if extensao not in EXTENSOES_IMAGEM:
        # secure_filename pode remover a extensão de nomes só com acentos/símbolos
        extensao = arquivo.filename.rsplit(".", 1)[-1].lower()
    if extensao not in EXTENSOES_IMAGEM:
        raise ValueError(f"extensão de imagem não permitida: {arquivo.filename!r}")

    nome_arquivo = f"{uuid.uuid4().hex}.{extensao}"
    arquivo.save(os.path.join(current_app.config["UPLOAD_FOLDER"], nome_arquivo))
    current_app.logger.debug(
        "Upload salvo: %s (original: %s)", nome_arquivo, nome_seguro or arquivo.filename
    )
    return PREFIXO_UPLOAD + nome_arquivo


def _apagar_imagem(caminho):
    """Apaga uma foto enviada por usuário. Fotos do seed (img/recipes/) ficam."""
    if not caminho or not caminho.startswith(PREFIXO_UPLOAD):
        return
    nome_arquivo = os.path.basename(caminho)
    try:
        os.remove(os.path.join(current_app.config["UPLOAD_FOLDER"], nome_arquivo))
        current_app.logger.debug("Upload apagado: %s", nome_arquivo)
    except FileNotFoundError:
        current_app.logger.warning("Upload %s não encontrado para apagar", nome_arquivo)
    except OSError:
        current_app.logger.exception("Erro ao apagar o upload %s", nome_arquivo)


def _preencher_receita(receita, form):
    """Copia os campos do form para o model (a imagem é tratada à parte)."""
    receita.titulo = form.titulo.data
    receita.descricao = form.descricao.data
    receita.ingredientes = form.ingredientes.data
    receita.modo_preparo = form.modo_preparo.data
    receita.tempo_min = form.tempo_min.data
    receita.dificuldade = form.dificuldade.data
    receita.categoria_id = form.categoria_id.data
    receita.tags = form.tags.data or ""


def _receita_do_autor(id, acao):
    """Busca a receita e garante que o usuário logado é o autor (senão 404/403)."""
    receita = db.session.get(Receita, id)
    if receita is None:
        current_app.logger.warning(
            "Usuário %s tentou %s a receita inexistente %s", current_user.id, acao, id
        )
        abort(404)
    if receita.autor_id != current_user.id:
        current_app.logger.warning(
            "Usuário %s tentou %s a receita %s sem permissão (autor: %s)",
            current_user.id,
            acao,
            receita.id,
            receita.autor_id,
        )
        abort(403)
    return receita


def _render_form(form, receita=None):
    return render_template(
        "receitas/form.html",
        form=form,
        receita=receita,
        tags_conhecidas=TAGS_CONHECIDAS,
        section="Editar receita" if receita else "Nova receita",
    )


# --------------------------------------------------------------------- rotas


@bp.route("/receitas/nova", methods=["GET", "POST"])
@login_required
def nova():
    form = ReceitaForm()

    if form.validate_on_submit():
        receita = Receita(autor_id=current_user.id)
        _preencher_receita(receita, form)

        arquivo = _arquivo_enviado(form)
        if arquivo:
            try:
                receita.imagem = _salvar_imagem(arquivo)
            except (OSError, ValueError):
                current_app.logger.exception(
                    "Erro no upload da foto de nova receita (usuário %s)", current_user.id
                )
                flash("Não foi possível salvar a foto. Tente novamente com outra imagem.", "danger")
                return _render_form(form)

        db.session.add(receita)
        db.session.commit()
        current_app.logger.info(
            "Receita %s criada pelo usuário %s (%r, categoria %s)",
            receita.id,
            current_user.id,
            receita.titulo,
            receita.categoria.slug,
        )
        flash("Receita publicada com sucesso!", "success")
        return redirect(url_for("comentarios.detalhe", id=receita.id))

    if request.method == "POST":
        current_app.logger.debug(
            "Formulário de nova receita inválido (usuário %s): %s", current_user.id, form.errors
        )
    return _render_form(form)


@bp.route("/receitas/<int:id>/editar", methods=["GET", "POST"])
@login_required
def editar(id):
    receita = _receita_do_autor(id, "editar")
    # obj=receita deixa o formulário já preenchido no GET
    form = ReceitaForm(obj=receita)

    if form.validate_on_submit():
        imagem_antiga = receita.imagem
        nova_imagem = None

        arquivo = _arquivo_enviado(form)
        if arquivo:
            try:
                nova_imagem = _salvar_imagem(arquivo)
            except (OSError, ValueError):
                current_app.logger.exception(
                    "Erro no upload da foto da receita %s (usuário %s)", receita.id, current_user.id
                )
                flash("Não foi possível salvar a nova foto. Tente novamente.", "danger")
                return _render_form(form, receita)

        _preencher_receita(receita, form)
        if nova_imagem:
            receita.imagem = nova_imagem
        elif form.remover_imagem.data:
            receita.imagem = None
        db.session.commit()

        # Só apaga o arquivo antigo depois que o banco já aponta para o novo.
        foto_mudou = receita.imagem != imagem_antiga
        if foto_mudou:
            _apagar_imagem(imagem_antiga)

        current_app.logger.info(
            "Receita %s editada pelo usuário %s (foto alterada: %s)",
            receita.id,
            current_user.id,
            "sim" if foto_mudou else "não",
        )
        flash("Receita atualizada com sucesso!", "success")
        return redirect(url_for("comentarios.detalhe", id=receita.id))

    if request.method == "POST":
        current_app.logger.debug(
            "Formulário de edição inválido (receita %s, usuário %s): %s",
            receita.id,
            current_user.id,
            form.errors,
        )
    return _render_form(form, receita)


@bp.route("/receitas/<int:id>/excluir", methods=["POST"])
@login_required
def excluir(id):
    receita = _receita_do_autor(id, "excluir")
    titulo = receita.titulo
    slug_categoria = receita.categoria.slug
    imagem = receita.imagem

    db.session.delete(receita)  # os comentários vão junto (cascade no model)
    db.session.commit()
    _apagar_imagem(imagem)

    current_app.logger.info(
        "Receita %s (%r) excluída pelo usuário %s", id, titulo, current_user.id
    )
    flash(f"Receita \"{titulo}\" excluída.", "info")
    return redirect(url_for("main.categoria", slug=slug_categoria))
