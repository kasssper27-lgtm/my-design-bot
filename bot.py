import os
import base64
import requests
import telebot
import cloudinary
import cloudinary.uploader
import cloudinary.utils
from dotenv import load_dotenv
import time
import textwrap
import math # Добавили математику для расчета высоты

load_dotenv()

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
    bot.reply_to(message, "Привет! Пришли мне фото, а затем текст. Сделаю 3 варианта дизайна.")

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
    
    # Ограничиваем длину, чтобы ссылки не ломались
    if len(text) > 200:
        text = text[:197] + "..."
        bot.reply_to(message, "Текст был слишком длинным, я его немного сократил для дизайна.")
    
    # --- УМНАЯ ЛОГИКА ---
    text_len = len(text)
    
    # Переносим текст на строки (по 22 символа для лучшей читаемости)
    if text_len > 25:
        formatted_text = "\n".join(textwrap.wrap(text, width=22))
    else:
        formatted_text = text
    
    # Считаем количество строк
    lines = formatted_text.count('\n') + 1
    
    # Адаптивный размер шрифта
    if text_len < 20:
        f_size = 130
    elif text_len < 60:
        f_size = 90
    else:
        f_size = 55

    # Адаптивная высота мазка (базовая 300px + по 90px на каждую строку)
    brush_height = max(300, lines * 90 + 150) 
    
    # Позиция текста: центрируем его по высоте мазка
    text_y_offset = 350 + (brush_height // 2) - (f_size // 2)

    photo_path = user_data[user_id]['photo_path']
    bot.send_message(user_id, "Генерирую 3 варианта... ⏳")
    
    try:
        upload_result = cloudinary.uploader.upload(photo_path)
        public_id = upload_result['public_id']
        
        base_step = [{'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'}]
        
        # --- ВАРИАНТ 1: Мазок и текст ВНИЗУ ---
        v1_transformation = base_step + [
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'south', 
                'y': 350, 
                'width': 950, 
                'height': brush_height, # Динамическая высота
                'crop': 'fill'
            },
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text},
                'color': 'white', 'width': 850, 'crop': 'fit', 'gravity': 'south', 'y': text_y_offset
            }
        ]
        
        # --- ВАРИАНТ 2: Мазок и текст ВВЕРХУ ---
        v2_transformation = base_step + [
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'north', 
                'y': 350, 
                'width': 950, 
                'height': brush_height, 
                'crop': 'fill'
            },
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text},
                'color': 'white', 'width': 850, 'crop': 'fit', 'gravity': 'north', 'y': text_y_offset
            }
        ]
        
        # --- ВАРИАНТ 3: Минимализм (Текст по центру с красивой тенью) ---
        v3_transformation = base_step + [
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text},
                'color': 'white', 
                'width': 900, 'crop': 'fit', 
                'gravity': 'center',
                'effect': 'shadow:70:10:co_rgb:000000' # Мощная тень для читаемости
            }
        ]
        
        # Получаем ссылки (добавлен secure=True для HTTPS)
        url1, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v1_transformation, secure=True)
        url2, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v2_transformation, secure=True)
        url3, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v3_transformation, secure=True)
        
        def send_image_from_url(url, caption):
            try:
                response = requests.get(url, timeout=15)
                response.raise_for_status()
                bot.send_photo(user_id, response.content, caption=caption)
            except Exception as e:
                bot.send_message(user_id, f"Не удалось отправить {caption}: {e}")

        send_image_from_url(url1, "Вариант 1: Классика (внизу)")
        time.sleep(1) 
        send_image_from_url(url2, "Вариант 2: Заголовок (вверху)")
        time.sleep(1)
        send_image_from_url(url3, "Вариант 3: Минимализм (по центру)")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка генерации: {e}")
    
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
