# Imagen común de los servicios del gemelo en Python (UD-06 modelo, UD-07 diagnóstico, UD-08 control, UD-09 alertas,
# UD-10 escenarios). El código se monta de solo
# lectura desde ./src y los parámetros del modelo desde ./modelos, de modo que una recalibración no exige reconstruir.
FROM python:3.12.7-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
USER nobody
