"""Testes de cadastro, login, logout e perfil."""
import os
import tempfile
import unittest
from pathlib import Path

from app import create_app, db
from app.models import Usuario
from config import Config

# Usuária que já existe no banco antes de cada teste
ANA_EMAIL = "ana@example.com"
ANA_SENHA = "senha-ana"


class AuthTest(unittest.TestCase):
    def setUp(self):
        # Cada teste usa um banco e uma pasta de log temporários
        self.pasta_temporaria = tempfile.TemporaryDirectory()
        pasta = self.pasta_temporaria.name

        class ConfigTeste(Config):
            TESTING = True
            SECRET_KEY = "chave-teste"
            SQLALCHEMY_DATABASE_URI = f"sqlite:///{Path(pasta, 'teste.db').as_posix()}"
            LOG_DIR = os.path.join(pasta, "logs")
            UPLOAD_FOLDER = os.path.join(pasta, "uploads")
            WTF_CSRF_ENABLED = False

        self.app = create_app(ConfigTeste)
        self.navegador = self.app.test_client()

        with self.app.app_context():
            db.create_all()
            ana = Usuario(nome="Ana Cozinheira", email=ANA_EMAIL)
            ana.set_senha(ANA_SENHA)
            db.session.add(ana)
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        for handler in self.app.logger.handlers:
            handler.close()
        self.app.logger.handlers.clear()
        self.pasta_temporaria.cleanup()

    # ---------- atalhos ----------

    def cadastrar(self, **alteracoes):
        """Envia o cadastro do Bruno; dá para trocar qualquer campo."""
        dados = {
            "nome": "Bruno Leitor",
            "email": "bruno@example.com",
            "senha": "senha-bruno",
            "confirmar_senha": "senha-bruno",
        }
        dados.update(alteracoes)
        return self.navegador.post("/cadastro", data=dados)

    def entrar(self, senha=ANA_SENHA, endereco="/login"):
        """Faz login como Ana."""
        return self.navegador.post(endereco, data={"email": ANA_EMAIL, "senha": senha})

    def esta_logado(self):
        with self.navegador.session_transaction() as sessao:
            return "_user_id" in sessao

    def buscar_usuario(self, email):
        with self.app.app_context():
            return Usuario.query.filter_by(email=email).first()

    # ---------- cadastro ----------

    def test_pagina_de_cadastro_abre(self):
        pagina = self.navegador.get("/cadastro")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Criar conta", pagina.text)

    def test_cadastro_valido_salva_usuario_e_vai_para_login(self):
        resposta = self.cadastrar(email="  Bruno@Example.COM ")

        self.assertEqual(resposta.status_code, 302)
        self.assertIn("/login", resposta.location)

        bruno = self.buscar_usuario("bruno@example.com")  # e-mail salvo limpo e minúsculo
        self.assertIsNotNone(bruno)
        self.assertNotEqual(bruno.senha_hash, "senha-bruno")  # senha não fica em texto puro
        self.assertTrue(bruno.checa_senha("senha-bruno"))

    def test_cadastro_mostra_sucesso(self):
        self.cadastrar()
        pagina = self.navegador.get("/login")  # a mensagem aparece na página seguinte

        self.assertIn("Conta criada! Agora é só entrar.", pagina.text)

    def test_cadastro_em_branco_mostra_erros(self):
        pagina = self.cadastrar(nome="", email="", senha="", confirmar_senha="")

        for erro in ["Informe seu nome.", "Informe seu e-mail.", "Crie uma senha.", "Repita a senha."]:
            self.assertIn(erro, pagina.text)
        self.assertIsNone(self.buscar_usuario(""))

    def test_cadastro_recusa_email_repetido(self):
        pagina = self.cadastrar(email=ANA_EMAIL)

        self.assertIn("Este e-mail já está cadastrado.", pagina.text)
        with self.app.app_context():
            self.assertEqual(Usuario.query.count(), 1)

    def test_cadastro_recusa_senhas_diferentes(self):
        pagina = self.cadastrar(confirmar_senha="outra-senha")

        self.assertIn("As senhas não conferem.", pagina.text)
        self.assertIsNone(self.buscar_usuario("bruno@example.com"))

    def test_cadastro_recusa_senha_curta(self):
        pagina = self.cadastrar(senha="123", confirmar_senha="123")

        self.assertIn("A senha deve ter entre 6 e 128 caracteres.", pagina.text)
        self.assertIsNone(self.buscar_usuario("bruno@example.com"))

    # ---------- login ----------

    def test_login_certo_vai_para_inicio(self):
        resposta = self.entrar()

        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(resposta.location.endswith("/"))
        self.assertTrue(self.esta_logado())

    def test_login_com_senha_errada_nao_entra(self):
        pagina = self.entrar(senha="senha-errada")

        self.assertIn("E-mail ou senha incorretos.", pagina.text)
        self.assertFalse(self.esta_logado())

    def test_login_volta_para_pagina_pedida(self):
        resposta = self.entrar(endereco="/login?next=/perfil")

        self.assertTrue(resposta.location.endswith("/perfil"))

    def test_login_ignora_site_externo_no_next(self):
        resposta = self.entrar(endereco="/login?next=//evil.com")

        self.assertNotIn("evil.com", resposta.location)

    # ---------- perfil e logout ----------

    def test_perfil_sem_login_manda_para_login(self):
        resposta = self.navegador.get("/perfil")

        self.assertEqual(resposta.status_code, 302)
        self.assertIn("/login", resposta.location)

    def test_perfil_mostra_dados_da_usuaria(self):
        self.entrar()
        pagina = self.navegador.get("/perfil")

        self.assertEqual(pagina.status_code, 200)
        self.assertIn("Ana Cozinheira", pagina.text)
        self.assertIn(ANA_EMAIL, pagina.text)

    def test_logout_encerra_a_sessao(self):
        self.entrar()
        self.navegador.get("/logout")

        self.assertFalse(self.esta_logado())
        self.assertEqual(self.navegador.get("/perfil").status_code, 302)

    # ---------- log ----------

    def test_log_nunca_guarda_senhas(self):
        self.cadastrar()
        self.entrar(senha="senha-errada")
        self.entrar()

        log = Path(self.app.config["LOG_DIR"], "gula.log").read_text(encoding="utf-8")
        for senha in ["senha-bruno", "senha-errada", ANA_SENHA]:
            self.assertNotIn(senha, log)


if __name__ == "__main__":
    unittest.main()
