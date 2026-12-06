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
    bot.reply_to(message, "Привет! Пришли мне фото, а затем текст. Сделаю 2 стильных варианта.")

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
    
    # Делаем текст шире (по 32 символа в строке), чтобы заполнить пространство
    if text_len > 35:
        formatted_text = "\n".join(textwrap.wrap(text, width=32))
    else:
        formatted_text = text
        
    # Адаптивный размер шрифта (для длинного текста - компактнее)
    if text_len < 25:
        f_size = 110
    elif text_len < 80:
        f_size = 75
    else:
        f_size = 55 # Мелкий, но аккуратный шрифт для длинного текста
    
    photo_path = user_data[user_id]['photo_path']
    bot.send_message(user_id, "Генерирую 2 стильных варианта... ⏳")
    
    try:
        upload_result = cloudinary.uploader.upload(photo_path)
        public_id = upload_result['public_id']
        
        base_step = [{'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'}]
        
        # --- ВАРИАНТ 1: Классика (Мягкое затемнение внизу) ---
        if text_len <= 80:
            # Если текст короткий, используем бежевый мазок
            v1_transformation = base_step + [
                {'overlay': 'brush-stroke-panel-329639-2000', 'effect': 'colorize:100,co_rgb:E8D8C3', 'gravity': 'south', 'y': 300, 'width': 1000, 'crop': 'scale'},
                # Текст делаем почти на всю ширину (900 из 1080)
                {'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text}, 'color': 'white', 'width': 900, 'crop': 'fit', 'gravity': 'south', 'y': 380}
            ]
        else:
            # Если текст ДЛИННЫЙ - делаем красивое плавное затемнение с помощью черного мазка
            v1_transformation = base_step + [
                # Используем тот же мазок, но черный и полупрозрачный
                {'overlay': 'brush-stroke-panel-329639-2000', 'effect': 'colorize:100,co_rgb:000000', 'opacity': 60, 'gravity': 'south', 'y': 0, 'width': 1200, 'crop': 'scale'},
                # Текст
                {'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text}, 'color': 'white', 'width': 950, 'crop': 'fit', 'gravity': 'south', 'y': 250}
            ]
            
        # --- ВАРИАНТ 2: Минимализм (Просто текст с тенью, без плашек) ---
        v2_transformation = base_step + [
            {
                'overlay': {'font_family': "Playfair Display", 'font_size': f_size, 'text': formatted_text}, 
                'color': 'white', 
                'width': 950, # Почти на всю ширину
                'crop': 'fit', 
                'gravity': 'south', 
                'y': 250,
                # Добавляем мощную тень, чтобы текст читался на любом фоне
                'effect': 'shadow:80:15:co_rgb:000000' 
            }
        ]
        
        url1, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v1_transformation, secure=True)
        url2, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v2_transformation, secure=True)
        
        def send_image_from_url(url, caption):
            try:
                response = requests.get(url, timeout=20)
                response.raise_for_status()
                bot.send_photo(user_id, response.content, caption=caption)
            except Exception as e:
                bot.send_message(user_id, f"Не удалось отправить {caption}: {e}")

        send_image_from_url(url1, "Вариант 1: Плавное затемнение / Мазок")
        time.sleep(1) 
        send_image_from_url(url2, "Вариант 2: Минимализм (текст с тенью)")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка генерации: {e}")
    
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
