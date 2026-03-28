FROM python:3.11-alpine

WORKDIR /app

# Install build dependencies for reportlab (fonts, etc.)
RUN apk update && \
    apk add --no-cache gcc libc-dev ttf-dejavu

COPY services/self-healing-engine/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY services/self-healing-engine/ .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
