FROM python:3.13-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# ffmpeg (py-tgcalls decode ke liye), curl, unzip, git, deno (yt-dlp ke liye)
RUN apt-get update -y && \
    apt-get install -y --no-install-recommends ffmpeg curl unzip git && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* && \
    (curl -fsSL https://deno.land/install.sh | sh || true)

ENV DENO_INSTALL=/root/.deno
ENV PATH="${DENO_INSTALL}/bin:${PATH}"

COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p cache downloads IstkharMusic/cookies

CMD ["bash", "start"]
