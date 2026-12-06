import os
import base64
import requests
import telebot
import cloudinary
import cloudinary.uploader
import cloudinary.utils
from dotenv import load_dotenv
import time

load_dotenv()

# --- Конфигурация ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET")
)

bot = telebot.TeleBot(BOT_TOKEN)
user_data = {}

@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(message, "Привет! Пришли мне фото, а затем текст. Я сделаю 3 варианта дизайна для Stories.")

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    file_id = message.photo[-1].file_id
    file_info = bot.get_file(file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    
    with open(f"temp_{message.from_user.id}.jpg", 'wb') as new_file:
        new_file.write(downloaded_file)
    
    user_data[message.from_user.id] = {'photo_path': f"temp_{message.from_user.id}.jpg"}
    bot.reply_to(message, "Фото получил! Теперь пришли текст.")

@bot.message_handler(content_types=['text'])
def handle_text(message):
    user_id = message.from_user.id
    if user_id not in user_data:
        bot.reply_to(message, "Сначала пришли фото.")
        return
    
    text = message.text
    photo_path = user_data[user_id]['photo_path']
    bot.send_message(user_id, "Анализирую и генерирую 3 варианта... ⏳")
    
    # 1. Запрос к Gemini (необязательный, но пусть будет)
    # ... (логика Gemini остается прежней, я сократил её для удобства, 
    # но в вашем коде она есть. Если хотите, чтобы бот писал советы, оставьте старый блок с Gemini).
    
    # 2. Генерируем 3 варианта через Cloudinary
    try:
        upload_result = cloudinary.uploader.upload(photo_path)
        public_id = upload_result['public_id']
        
        # Базовый шаг для всех вариантов (обрезка 1080x1920)
        base_step = [{'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'}]
        
        # --- ВАРИАНТ 1: Мазок и текст ВНИЗУ ---
        v1_transformation = base_step + [
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'south', 'y': 350, 'width': 950, 'crop': 'scale'
            },
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': 100, 'text': text},
                'color': 'white', 'width': 850, 'crop': 'fit', 'gravity': 'south', 'y': 420
            }
        ]
        
        # --- ВАРИАНТ 2: Мазок и текст ВВЕРХУ ---
        v2_transformation = base_step + [
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'north', 'y': 350, 'width': 950, 'crop': 'scale'
            },
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': 100, 'text': text},
                'color': 'white', 'width': 850, 'crop': 'fit', 'gravity': 'north', 'y': 420
            }
        ]
        
        # --- ВАРИАНТ 3: Минимализм (Только текст по центру с тенью) ---
        v3_transformation = base_step + [
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': 120, 'text': text},
                'color': 'white', 
                'width': 900, 'crop': 'fit', 
                'gravity': 'center',
                'effect': 'shadow:50:5:co_rgb:000000' # Добавляем тень, чтобы текст читался на светлом фоне
            }
        ]
        
        # Получаем ссылки на все 3 варианта
        url1, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v1_transformation)
        url2, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v2_transformation)
        url3, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v3_transformation)
        
        # Отправляем пользователю
        bot.send_photo(user_id, url1, caption="Вариант 1: Классика (внизу)")
        time.sleep(1) # Небольшая пауза, чтобы Telegram не ругался на спам
        bot.send_photo(user_id, url2, caption="Вариант 2: Заголовок (вверху)")
        time.sleep(1)
        bot.send_photo(user_id, url3, caption="Вариант 3: Минимализм (по центру)")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка генерации: {e}")
    
    # Очистка
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
