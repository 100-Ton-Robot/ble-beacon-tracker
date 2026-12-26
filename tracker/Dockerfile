# Home Assistant builds the add-on from this folder alone.
# Python 3.13.18 on Debian trixie, pinned by digest (multi-arch index: amd64 and arm64). 3.13.18 has security
# fixes, so it was taken without the usual 14 days' wait.
FROM python:3.13.18-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

WORKDIR /app
COPY ble_tracker/ /app/ble_tracker/
ENV PYTHONUNBUFFERED=1

CMD ["python3", "-m", "ble_tracker", "addon"]
