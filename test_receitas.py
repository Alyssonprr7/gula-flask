import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app, db
from app.models import Categoria, Comentario, Receita, Usuario
from config import Config

# Cabeçalho mínimo de um PNG: o conteúdo não importa, só a extensão é validada.
PNG_FALSO = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def _foto(nome="prato.png"):
    return (io.BytesIO(PNG_FALSO), nome)


class ReceitasTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name, "test.db").as_posix()
        self.upload_dir = os.path.join(self.temp_dir.name, "uploads")
        self.log_dir = os.path.join(self.temp_dir.name, "logs")

        class TestConfig(Config):
            TESTING = True
            SECRET_KEY = "test-key"
            SQLALCHEMY_DATABASE_URI = f"sqlite:///{database_path}"
            LOG_DIR = self.log_dir
            UPLOAD_FOLDER = self.upload_dir
            WTF_CSRF_ENABLED = False

        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()
            salgados = Categoria(nome="Salgadas", slug="salgados")
            doces = Categoria(nome="Doces", slug="doces")
            autor = Usuario(nome="Ana Cozinheira", email="ana@example.com")
            autor.set_senha("senha-ana")
            outro = Usuario(nome="Bruno Leitor", email="bruno@example.com")
            outro.set_senha("senha-bruno")
            db.session.add_all([salgados, doces, autor, outro])
            db.session.flush()

            receita = Receita(
                titulo="Bolo de fubá",
                descricao="Bolo fofinho de fubá para o café da tarde.",
                ingredientes="2 xícaras de fubá\n3 ovos",
                modo_preparo="Misture tudo.\nAsse por 40 minutos.",
                tempo_min=50,
                dificuldade="fácil",
                imagem="img/recipes/bolo-fuba.jpg",
                tags="oven",
                categoria=doces,
                autor=autor,
            )
            db.session.add(receita)
            db.session.commit()

            self.salgados_id = salgados.id
            self.doces_id = doces.id
            self.autor_id = autor.id
            self.outro_id = outro.id
            self.receita_id = receita.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        for handler in self.app.logger.handlers:
            handler.close()
        self.app.logger.handlers.clear()
        self.temp_dir.cleanup()

    # ------------------------------------------------------------ auxiliares

    def _login_as(self, user_id):
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(user_id)
            sess["_fresh"] = True

    def _dados(self, **extra):
        dados = {
            "titulo": "Coxinha de jaca",
            "descricao": "Coxinha vegana com recheio de jaca temperada.",
            "ingredientes": "  500 g de jaca verde \n\n2 xícaras de farinha\n",
            "modo_preparo": "Cozinhe a jaca.\nModele as coxinhas.\nFrite até dourar.",
            "tempo_min": "60",
            "dificuldade": "média",
            "categoria_id": str(self.salgados_id),
            "tags": "Frito, Vegano",
        }
        dados.update(extra)
        return dados

    def _log(self):
        for handler in self.app.logger.handlers:
            handler.flush()
        with open(os.path.join(self.log_dir, "gula.log"), encoding="utf-8") as arquivo:
            return arquivo.read()

    def _uploads(self):
        return sorted(f for f in os.listdir(self.upload_dir) if not f.startswith("."))

    # ------------------------------------------------------------------ nova

    def test_nova_requires_login(self):
        get_resp = self.client.get("/receitas/nova")
        post_resp = self.client.post("/receitas/nova", data=self._dados())

        self.assertEqual(get_resp.status_code, 302)
        self.assertIn("/login", get_resp.headers["Location"])
        self.assertEqual(post_resp.status_code, 302)
        self.assertIn("/login", post_resp.headers["Location"])
        with self.app.app_context():
            self.assertEqual(Receita.query.count(), 1)

    def test_nova_form_lists_categories_and_difficulties(self):
        self._login_as(self.autor_id)
        response = self.client.get("/receitas/nova")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Nova receita", response.data)
        self.assertIn(b'enctype="multipart/form-data"', response.data)
        self.assertIn(b"Salgadas", response.data)
        self.assertIn(b"Doces", response.data)
        self.assertIn("Difícil".encode(), response.data)
        self.assertNotIn(b"Excluir receita", response.data)

    def test_create_recipe_with_photo_appears_in_category_and_detail(self):
        self._login_as(self.autor_id)
        response = self.client.post(
            "/receitas/nova",
            data=self._dados(imagem=_foto("Minha Foto ÁÉ.PNG")),
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            receita = Receita.query.filter_by(titulo="Coxinha de jaca").one()
            self.assertEqual(receita.autor_id, self.autor_id)
            self.assertEqual(receita.categoria_id, self.salgados_id)
            self.assertEqual(receita.tempo_min, 60)
            self.assertEqual(receita.ingredientes, "500 g de jaca verde\n2 xícaras de farinha")
            self.assertEqual(receita.tags, "fried,vegan")
            self.assertTrue(receita.imagem.startswith("uploads/"))
            self.assertTrue(receita.imagem.endswith(".png"))
            nova_id = receita.id
            nome_arquivo = os.path.basename(receita.imagem)

        self.assertTrue(response.headers["Location"].endswith(f"/receitas/{nova_id}"))
        self.assertEqual(self._uploads(), [nome_arquivo])

        detalhe = self.client.get(f"/receitas/{nova_id}")
        self.assertIn(b"Receita publicada com sucesso!", detalhe.data)
        self.assertIn(b"Coxinha de jaca", detalhe.data)
        self.assertIn(b"500 g de jaca verde", detalhe.data)

        categoria = self.client.get("/categoria/salgados")
        self.assertIn(b"Coxinha de jaca", categoria.data)
        self.assertNotIn(b"Coxinha de jaca", self.client.get("/categoria/doces").data)
        self.assertIn(b"Coxinha de jaca", self.client.get("/categoria/salgados?tag=vegan").data)

        self.assertRegex(self._log(), rf"Receita {nova_id} criada pelo usuário {self.autor_id}")

    def test_create_recipe_without_photo(self):
        self._login_as(self.autor_id)
        response = self.client.post("/receitas/nova", data=self._dados())

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            receita = Receita.query.filter_by(titulo="Coxinha de jaca").one()
            self.assertIsNone(receita.imagem)
        self.assertEqual(self._uploads(), [])

    def test_invalid_recipe_is_rejected(self):
        self._login_as(self.autor_id)

        sem_titulo = self.client.post("/receitas/nova", data=self._dados(titulo="  "))
        tempo_zero = self.client.post("/receitas/nova", data=self._dados(tempo_min="0"))
        tempo_texto = self.client.post("/receitas/nova", data=self._dados(tempo_min="abc"))
        dificuldade_ruim = self.client.post("/receitas/nova", data=self._dados(dificuldade="extrema"))
        categoria_ruim = self.client.post("/receitas/nova", data=self._dados(categoria_id="999"))
        arquivo_ruim = self.client.post(
            "/receitas/nova",
            data=self._dados(imagem=(io.BytesIO(b"MZ..."), "virus.exe")),
            content_type="multipart/form-data",
        )

        self.assertEqual(sem_titulo.status_code, 200)
        self.assertIn("Dê um título para a receita.".encode(), sem_titulo.data)
        self.assertEqual(tempo_zero.status_code, 200)
        self.assertIn(b"entre 1 e 1440 minutos", tempo_zero.data)
        self.assertEqual(tempo_texto.status_code, 200)
        self.assertIn("apenas números".encode(), tempo_texto.data)
        self.assertNotIn(b"entre 1 e 1440 minutos", tempo_texto.data)
        self.assertEqual(dificuldade_ruim.status_code, 200)
        self.assertEqual(categoria_ruim.status_code, 200)
        self.assertEqual(arquivo_ruim.status_code, 200)
        self.assertIn(b"Envie uma imagem JPG, PNG ou WEBP.", arquivo_ruim.data)

        with self.app.app_context():
            self.assertEqual(Receita.query.count(), 1)
        self.assertEqual(self._uploads(), [])

    # ---------------------------------------------------------------- editar

    def test_edit_form_comes_prefilled(self):
        self._login_as(self.autor_id)
        response = self.client.get(f"/receitas/{self.receita_id}/editar")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Editar receita", response.data)
        self.assertIn("Bolo de fubá".encode(), response.data)
        self.assertIn("2 xícaras de fubá".encode(), response.data)
        self.assertIn(b'value="50"', response.data)
        self.assertIn(f'<option selected value="{self.doces_id}">'.encode(), response.data)
        self.assertIn(b"img/recipes/bolo-fuba.jpg", response.data)
        self.assertIn(b"Excluir receita", response.data)

    def test_author_can_edit_and_change_photo(self):
        self._login_as(self.autor_id)

        primeira = self.client.post(
            f"/receitas/{self.receita_id}/editar",
            data=self._dados(titulo="Bolo de fubá cremoso", categoria_id=str(self.doces_id),
                             imagem=_foto("bolo.jpg")),
            content_type="multipart/form-data",
        )
        self.assertEqual(primeira.status_code, 302)
        self.assertTrue(primeira.headers["Location"].endswith(f"/receitas/{self.receita_id}"))
        with self.app.app_context():
            receita = db.session.get(Receita, self.receita_id)
            self.assertEqual(receita.titulo, "Bolo de fubá cremoso")
            self.assertEqual(receita.tempo_min, 60)
            foto_1 = receita.imagem
        self.assertTrue(foto_1.startswith("uploads/"))
        self.assertEqual(self._uploads(), [os.path.basename(foto_1)])

        # trocar a foto de novo apaga o arquivo anterior
        segunda = self.client.post(
            f"/receitas/{self.receita_id}/editar",
            data=self._dados(imagem=_foto("bolo2.webp")),
            content_type="multipart/form-data",
        )
        self.assertEqual(segunda.status_code, 302)
        with self.app.app_context():
            foto_2 = db.session.get(Receita, self.receita_id).imagem
        self.assertNotEqual(foto_1, foto_2)
        self.assertEqual(self._uploads(), [os.path.basename(foto_2)])

        # editar sem enviar arquivo mantém a foto
        self.client.post(f"/receitas/{self.receita_id}/editar", data=self._dados(titulo="Outro título"))
        with self.app.app_context():
            self.assertEqual(db.session.get(Receita, self.receita_id).imagem, foto_2)

        # remover a foto apaga o arquivo
        self.client.post(f"/receitas/{self.receita_id}/editar", data=self._dados(remover_imagem="y"))
        with self.app.app_context():
            self.assertIsNone(db.session.get(Receita, self.receita_id).imagem)
        self.assertEqual(self._uploads(), [])

        self.assertIn(f"Receita {self.receita_id} editada pelo usuário {self.autor_id}", self._log())

    def test_other_user_cannot_edit(self):
        self._login_as(self.outro_id)

        get_resp = self.client.get(f"/receitas/{self.receita_id}/editar")
        post_resp = self.client.post(
            f"/receitas/{self.receita_id}/editar", data=self._dados(titulo="Hackeado")
        )

        self.assertEqual(get_resp.status_code, 403)
        self.assertEqual(post_resp.status_code, 403)
        with self.app.app_context():
            self.assertEqual(db.session.get(Receita, self.receita_id).titulo, "Bolo de fubá")
        log = self._log()
        self.assertIn("WARNING", log)
        self.assertIn(
            f"Usuário {self.outro_id} tentou editar a receita {self.receita_id} sem permissão", log
        )

    def test_edit_unknown_recipe_returns_404(self):
        self._login_as(self.autor_id)
        self.assertEqual(self.client.get("/receitas/99999/editar").status_code, 404)

    # --------------------------------------------------------------- excluir

    def test_excluir_only_accepts_post(self):
        self._login_as(self.autor_id)
        self.assertEqual(self.client.get(f"/receitas/{self.receita_id}/excluir").status_code, 405)

    def test_excluir_requires_login(self):
        response = self.client.post(f"/receitas/{self.receita_id}/excluir")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Receita, self.receita_id))

    def test_other_user_cannot_delete(self):
        self._login_as(self.outro_id)
        response = self.client.post(f"/receitas/{self.receita_id}/excluir")

        self.assertEqual(response.status_code, 403)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Receita, self.receita_id))
        self.assertIn(
            f"Usuário {self.outro_id} tentou excluir a receita {self.receita_id} sem permissão",
            self._log(),
        )

    def test_author_can_delete_recipe_with_comments_and_photo(self):
        self._login_as(self.autor_id)
        self.client.post(
            f"/receitas/{self.receita_id}/editar",
            data=self._dados(categoria_id=str(self.doces_id), imagem=_foto()),
            content_type="multipart/form-data",
        )
        self.assertEqual(len(self._uploads()), 1)
        with self.app.app_context():
            db.session.add(Comentario(texto="Delícia!", nota=5,
                                      receita_id=self.receita_id, autor_id=self.outro_id))
            db.session.commit()

        response = self.client.post(f"/receitas/{self.receita_id}/excluir")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/categoria/doces"))
        with self.app.app_context():
            self.assertIsNone(db.session.get(Receita, self.receita_id))
            self.assertEqual(Comentario.query.count(), 0)
        self.assertEqual(self._uploads(), [])
        self.assertEqual(self.client.get(f"/receitas/{self.receita_id}").status_code, 404)
        self.assertIn(f"excluída pelo usuário {self.autor_id}", self._log())

    def test_deleting_seed_recipe_keeps_static_image(self):
        self._login_as(self.autor_id)
        self.client.post(f"/receitas/{self.receita_id}/excluir")
        foto_seed = Path(self.app.static_folder, "img", "recipes", "bolo-fuba.jpg")
        self.assertTrue(foto_seed.exists())

    def test_upload_error_logs_exception_and_aborts_save(self):
        self._login_as(self.autor_id)
        with patch("werkzeug.datastructures.FileStorage.save", side_effect=OSError("disco cheio")):
            response = self.client.post(
                "/receitas/nova",
                data=self._dados(imagem=_foto("erro.png")),
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Não foi possível salvar a foto".encode(), response.data)
        with self.app.app_context():
            self.assertEqual(Receita.query.count(), 1)
        log = self._log()
        self.assertIn("ERROR", log)
        self.assertIn("Erro no upload da foto de nova receita", log)
        self.assertIn("OSError: disco cheio", log)


class ReceitasCsrfTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name, "csrf.db").as_posix()

        class CsrfConfig(Config):
            TESTING = True
            SECRET_KEY = "csrf-secret"
            SQLALCHEMY_DATABASE_URI = f"sqlite:///{database_path}"
            LOG_DIR = os.path.join(self.temp_dir.name, "logs_csrf")
            UPLOAD_FOLDER = os.path.join(self.temp_dir.name, "uploads_csrf")
            WTF_CSRF_ENABLED = True

        self.app = create_app(CsrfConfig)
        self.client = self.app.test_client()

        with self.app.app_context():
            db.create_all()
            cat = Categoria(nome="Bar", slug="bar")
            user = Usuario(nome="Carla", email="carla@example.com")
            user.set_senha("123456")
            db.session.add_all([cat, user])
            db.session.flush()
            rec = Receita(titulo="Mojito", descricao="Hortelã e limão.", ingredientes="Rum",
                          modo_preparo="Misture tudo.", tempo_min=5, dificuldade="fácil",
                          categoria=cat, autor=user)
            db.session.add(rec)
            db.session.commit()
            self.rec_id = rec.id
            self.user_id = user.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        for handler in self.app.logger.handlers:
            handler.close()
        self.app.logger.handlers.clear()
        self.temp_dir.cleanup()

    def test_csrf_protection_on_form_and_delete(self):
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.user_id)
            sess["_fresh"] = True

        page = self.client.get(f"/receitas/{self.rec_id}/editar")
        self.assertIn(b'name="csrf_token"', page.data)

        self.assertEqual(self.client.post(f"/receitas/{self.rec_id}/excluir").status_code, 400)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Receita, self.rec_id))


if __name__ == "__main__":
    unittest.main()
