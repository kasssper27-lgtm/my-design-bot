import os
import base64
import requests
import telebot
import cloudinary
import cloudinary.uploader
import cloudinary.utils
from dotenv import load_dotenv
import time
import re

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
    bot.reply_to(message, "Привет! Пришли мне фото, а затем короткий текст (до 120 символов). Сделаю 2 красивых варианта.")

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
    
    # ЗАЩИТА ОТ ОШИБКИ 400 (Слишком длинная ссылка)
    if len(text) > 130:
        bot.reply_to(message, "⚠️ Текст слишком длинный для красивого дизайна (ссылка сломается). Пожалуйста, сократи его до 130 символов (это примерно 2-3 предложения).")
        return
    
    # --- УМНЫЙ ПЕРЕНОС ПО СМЫСЛУ ---
    def format_text(text):
        # Если текст короткий, возвращаем как есть
        if len(text) < 40:
            return text
        
        # Разбиваем по точкам, восклицательным или вопросительным знакам
        sentences = re.split(r'(?<=[.!?]) +', text)
        blocks = []
        current_block = ""
        
        for s in sentences:
            # Если предложение длинное, просто переносим по словам
            if len(s) > 30:
                words = s.split()
                line = ""
                for w in words:
                    if len(line) + len(w) < 30:
                        line += w + " "
                    else:
                        blocks.append(line.strip())
                        line = w + " "
                if line: blocks.append(line.strip())
            else:
                # Группируем короткие предложения вместе
                if len(current_block) + len(s) < 35:
                    current_block += s + " "
                else:
                    if current_block: blocks.append(current_block.strip())
                    current_block = s + " "
                    
        if current_block:
            blocks.append(current_block.strip())
            
        return "\n\n".join(blocks) # Два переноса для красивых абзацев

    formatted_text = format_text(text)
    text_len = len(text)
    
    # АДАПТИВНЫЙ РАЗМЕР ШРИФТА (чтобы влез в мазок)
    if text_len < 25:
        f_size = 110
    elif text_len < 60:
        f_size = 75
    else:
        f_size = 50

    photo_path = user_data[user_id]['photo_path']
    bot.send_message(user_id, "Генерирую 2 варианта... ⏳")
    
    try:
        upload_result = cloudinary.uploader.upload(photo_path)
        public_id = upload_result['public_id']
        
        base_step = [{'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'}]
        
        # ВАРИАНТ 1: Мазок и текст ВНИЗУ
        v1_transformation = base_step + [
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'south', 
                'y': 300,          # Отступ от низа
                'width': 900,      # Фиксированная ширина (высота подстроится сама)
                'crop': 'scale'
            },
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text},
                'color': 'white', 
                'width': 750,      # Ширина текстового блока
                'crop': 'fit', 
                'gravity': 'south', 
                'y': 380           # Центрируем по мазку
            }
        ]
        
        # ВАРИАНТ 2: Мазок и текст ВВЕРХУ
        v2_transformation = base_step + [
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'north', 
                'y': 300, 
                'width': 900, 
                'crop': 'scale'
            },
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text},
                'color': 'white', 
                'width': 750, 
                'crop': 'fit', 
                'gravity': 'north', 
                'y': 380
            }
        ]
        
        # Получаем ссылки
        url1, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v1_transformation, secure=True)
        url2, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v2_transformation, secure=True)
        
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
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка генерации: {e}")
    
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
