from flask import Flask
import os
import threading
import bot # Импортируем наш основной код бота

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is alive!", 200

def run_bot():
    # Запускаем нашего Telegram-бота
    bot.bot.infinity_polling()

if __name__ == "__main__":
    # Запускаем бота в фоновом потоке
    threading.Thread(target=run_bot, daemon=True).start()
    
    # Запускаем Flask-сервер на порту, который требует Render
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
