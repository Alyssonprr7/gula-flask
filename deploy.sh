#!/usr/bin/env bash
# Atualiza o site no PythonAnywhere depois de um push para a main.
#
# Uso (no console Bash do PythonAnywhere):
#   cd ~/gula-flask && ./deploy.sh
#
# O que faz: git pull, instala dependências, cria tabelas novas (se houver)
# e recarrega o web app tocando o arquivo WSGI.
set -euo pipefail

cd "$(dirname "$0")"

echo "==> Baixando as alterações da main"
git pull --ff-only origin main

echo "==> Instalando dependências"
source venv/bin/activate
pip install -q -r requirements.txt

echo "==> Criando tabelas novas (as existentes não são alteradas)"
flask init-db

# Arquivo WSGI do web app: /var/www/<usuario>_pythonanywhere_com_wsgi.py
# Pode ser sobrescrito com: WSGI_FILE=/caminho/do/arquivo ./deploy.sh
WSGI_FILE="${WSGI_FILE:-/var/www/$(echo "$USER" | tr '[:upper:]' '[:lower:]')_pythonanywhere_com_wsgi.py}"

if [ -f "$WSGI_FILE" ]; then
    touch "$WSGI_FILE"
    echo "==> Web app recarregado. Pronto!"
else
    echo "!! Arquivo WSGI não encontrado em $WSGI_FILE"
    echo "   Clique em Reload na aba Web ou rode: WSGI_FILE=/var/www/<arquivo>_wsgi.py ./deploy.sh"
    exit 1
fi
