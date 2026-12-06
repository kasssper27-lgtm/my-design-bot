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
    bot.reply_to(message, "Привет! Пришли мне фото, а затем текст (короткий или длинный). Сделаю 2 варианта.")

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
    
    text = message.text.strip()
    text_len = len(text)
    
    # Умный перенос слов для русского языка (по 28 символов)
    if text_len > 30:
        formatted_text = "\n".join(textwrap.wrap(text, width=28))
    else:
        formatted_text = text
    
    photo_path = user_data[user_id]['photo_path']
    bot.send_message(user_id, "Генерирую 2 варианта... ⏳")
    
    try:
        upload_result = cloudinary.uploader.upload(photo_path)
        public_id = upload_result['public_id']
        
        # Базовый шаг (обрезка под 9:16)
        base_step = [{'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'}]
        
        # --- ВАРИАНТ 1: Классика (внизу) ---
        if text_len <= 80:
            # Если текст КОРОТКИЙ - используем мазок
            v1_transformation = base_step + [
                {'overlay': 'brush-stroke-panel-329639-2000', 'effect': 'colorize:100,co_rgb:E8D8C3', 'gravity': 'south', 'y': 350, 'width': 900, 'crop': 'scale'},
                {'overlay': {'font_family': "Playfair Display", 'font_size': 85, 'text': formatted_text}, 'color': 'white', 'width': 750, 'crop': 'fit', 'gravity': 'south', 'y': 420}
            ]
        else:
            # Если текст ДЛИННЫЙ - делаем затемнение (градиент) и пишем поверх
            v1_transformation = base_step + [
                # Полупрозрачная черная плашка снизу (высота 800px)
                {'overlay': public_id, 'width': 1080, 'height': 800, 'crop': 'scale', 'effect': 'colorize:100,co_rgb:000000', 'opacity': 60, 'gravity': 'south'},
                {'overlay': {'font_family': "Playfair Display", 'font_size': 50, 'text': formatted_text}, 'color': 'white', 'width': 850, 'crop': 'fit', 'gravity': 'south', 'y': 150}
            ]
            
        # --- ВАРИАНТ 2: Минимализм (Текст по центру) ---
        if text_len <= 80:
            # Если текст КОРОТКИЙ - просто крупный текст по центру с тенью
            v2_transformation = base_step + [
                {'overlay': {'font_family': "Playfair Display", 'font_size': 110, 'text': formatted_text}, 'color': 'white', 'width': 900, 'crop': 'fit', 'gravity': 'center', 'effect': 'shadow:60:10:co_rgb:000000'}
            ]
        else:
            # Если текст ДЛИННЫЙ - текст по центру на размытой плашке
            v2_transformation = base_step + [
                # Размываем фон по центру
                {'overlay': public_id, 'width': 900, 'height': 900, 'crop': 'fill', 'effect': 'blur:1000', 'gravity': 'center'},
                # Кладем текст сверху
                {'overlay': {'font_family': "Playfair Display", 'font_size': 50, 'text': formatted_text}, 'color': 'white', 'width': 800, 'crop': 'fit', 'gravity': 'center'}
            ]
        
        # Генерируем ссылки
        url1, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v1_transformation, secure=True)
        url2, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v2_transformation, secure=True)
        
        # Умная отправка (скачиваем картинку, чтобы Телеграм не выдавал ошибку)
        def send_image_from_url(url, caption):
            try:
                response = requests.get(url, timeout=20)
                response.raise_for_status()
                bot.send_photo(user_id, response.content, caption=caption)
            except Exception as e:
                bot.send_message(user_id, f"Не удалось отправить {caption}: {e}")

        send_image_from_url(url1, "Вариант 1: Классика")
        time.sleep(1) 
        send_image_from_url(url2, "Вариант 2: Минимализм")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка генерации: {e}")
    
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
