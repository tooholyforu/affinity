#!/bin/zsh

cd "$(dirname "$0")" || exit 1
PORT="${AFFINITY_PORT:-8040}"
URL="http://127.0.0.1:${PORT}"
LOG_FILE=".affinity-server.log"
AFFINITY_LAN_IP="$(ipconfig getifaddr en0 2>/dev/null)"
if [ -z "$AFFINITY_LAN_IP" ]; then
  AFFINITY_LAN_IP="$(ipconfig getifaddr en1 2>/dev/null)"
fi
if [ -n "$AFFINITY_LAN_IP" ]; then
  export AFFINITY_PUBLIC_BASE="http://${AFFINITY_LAN_IP}:${PORT}"
else
  export AFFINITY_PUBLIC_BASE="$URL"
fi

pause_on_error() {
  echo
  read "?Нажмите Enter, чтобы закрыть окно..."
}

if ! command -v python3 >/dev/null 2>&1; then
  echo "ОШИБКА: на Mac не найден Python 3."
  echo "Установите его с https://www.python.org/downloads/macos/ и запустите файл снова."
  pause_on_error
  exit 1
fi

echo ""
echo "Affinity — локальный запуск"
echo "=========================="

if [ ! -x ".venv/bin/python" ]; then
  echo "1/3 Создаю локальное окружение Python..."
  if ! python3 -m venv .venv; then
    echo "ОШИБКА: не удалось создать окружение Python."
    pause_on_error
    exit 1
  fi
else
  echo "1/3 Локальное окружение уже создано."
fi

source .venv/bin/activate
echo "2/3 Проверяю библиотеки. При первом запуске это может занять несколько минут..."
if ! python -m pip install -r requirements.txt; then
  echo "ОШИБКА: не удалось установить библиотеки. Проверьте интернет-соединение."
  pause_on_error
  exit 1
fi

if curl --silent --fail "${URL}/health" >/dev/null 2>&1; then
  echo "3/3 Affinity уже работает: ${URL}"
  [ "${AFFINITY_NO_OPEN:-0}" = "1" ] || open "$URL"
  exit 0
fi

echo "3/3 Запускаю модель и жду готовности сервера..."
python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" >"$LOG_FILE" 2>&1 &
SERVER_PID=$!

cleanup() {
  kill "$SERVER_PID" >/dev/null 2>&1 || true
}
trap cleanup INT TERM EXIT

for attempt in {1..60}; do
  if curl --silent --fail "${URL}/health" >/dev/null 2>&1; then
    echo ""
    echo "ГОТОВО: Affinity работает по адресу ${URL}"
    echo "Не закрывайте это окно. Для остановки нажмите Ctrl+C."
    [ "${AFFINITY_NO_OPEN:-0}" = "1" ] || open "$URL"
    wait "$SERVER_PID"
    exit $?
  fi

  if ! kill -0 "$SERVER_PID" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo ""
echo "ОШИБКА: сервер Affinity не запустился."
echo "Диагностика:"
echo "----------------------------------------"
tail -n 30 "$LOG_FILE" 2>/dev/null || echo "Журнал запуска пуст."
echo "----------------------------------------"
pause_on_error
exit 1
