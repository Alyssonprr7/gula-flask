"""Cadastro, login, logout e perfil."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from app import db
from app.auth.forms import CadastroForm, LoginForm
from app.models import Usuario

bp = Blueprint("auth", __name__)


@bp.route("/cadastro", methods=["GET", "POST"])
def cadastro():
    form = CadastroForm()
    if form.validate_on_submit():
        usuario = Usuario(nome=form.nome.data, email=form.email.data)
        usuario.set_senha(form.senha.data)
        
        try:
            db.session.add(usuario)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Este e-mail já está cadastrado.", "danger")
            return render_template("auth/cadastro.html", form=form)

        current_app.logger.info("Usuário %s cadastrado", usuario.id)
        flash("Conta criada! Agora é só entrar.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/cadastro.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    form = LoginForm()
    
    if form.validate_on_submit():
        usuario = Usuario.query.filter_by(email=form.email.data).first()
        
        if usuario is None or not usuario.checa_senha(form.senha.data):
            current_app.logger.warning("Tentativa de login falhou")
            flash("E-mail ou senha incorretos.", "danger")
            return render_template("auth/login.html", form=form)

        login_user(usuario)
        current_app.logger.info("Usuário %s entrou", usuario.id)
        flash(f"Saudacoes, {usuario.nome}!", "success")

        # só aceita caminhos internos, ex.: /receitas/3
        destino = request.args.get("next")
        if not destino or not destino.startswith("/") or destino.startswith("//"):
            destino = url_for("main.index")
        return redirect(destino)

    return render_template("auth/login.html", form=form)


@bp.route("/logout")
@login_required
def logout():
    current_app.logger.info("Usuário %s saiu", current_user.id)
    logout_user()
    flash("Você saiu da sua conta.", "info")
    return redirect(url_for("main.index"))


@bp.route("/perfil")
@login_required
def perfil():
    return render_template(
        "auth/perfil.html",
        receitas=current_user.receitas,
        comentarios=current_user.comentarios,
    )
