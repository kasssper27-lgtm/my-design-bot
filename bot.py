import os
import requests
import telebot
import cloudinary
import cloudinary.uploader
import cloudinary.utils
from dotenv import load_dotenv
import time
from PIL import Image, ImageDraw, ImageFont
import io

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET")
)

bot = telebot.TeleBot(BOT_TOKEN)
user_data = {}

# Скачиваем шрифт при запуске, если его нет
FONT_PATH = "PlayfairDisplay-Regular.ttf"
if not os.path.exists(FONT_PATH):
    font_url = "https://github.com/google/fonts/raw/main/ofl/playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf"
    r = requests.get(font_url)
    with open(FONT_PATH, 'wb') as f:
        f.write(r.content)

@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(message, "Привет! Пришли мне фото, а затем любой текст. Сделаю красивый дизайн.")

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    file_id = message.photo[-1].file_id
    file_info = bot.get_file(file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    
    with open(f"temp_{message.from_user.id}.jpg", 'wb') as new_file:
        new_file.write(downloaded_file)
    
    user_data[message.from_user.id] = {'photo_path': f"temp_{message.from_user.id}.jpg"}
    bot.reply_to(message, "Фото получил! Теперь пришли текст.")

# --- Функция для красивого рисования текста ---
def draw_text_on_image(image_bytes, text, is_dark_bg=False):
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    draw = ImageDraw.Draw(img)
    width, height = img.size
    
    # Подбираем размер шрифта и переносим строки
    font_size = 90
    lines = []
    
    # Умный перенос строк
    import textwrap
    # Если текст длинный, уменьшаем шрифт и делаем больше символов в строке
    if len(text) > 100:
        font_size = 50
        wrap_width = 35
    elif len(text) > 50:
        font_size = 65
        wrap_width = 30
    else:
        font_size = 90
        wrap_width = 20
        
    lines = textwrap.wrap(text, width=wrap_width)
    
    font = ImageFont.truetype(FONT_PATH, font_size)
    
    # Вычисляем общую высоту текста
    line_height = font_size * 1.3
    total_text_height = len(lines) * line_height
    
    # Позиция (снизу, с отступом)
    y_offset = height - total_text_height - 250 
    
    for line in lines:
        # Центрируем каждую строку
        bbox = draw.textbbox((0, 0), line, font=font)
        line_width = bbox[2] - bbox[0]
        x = (width - line_width) / 2
        
        # Рисуем тень (черный текст со смещением)
        draw.text((x+4, y_offset+4), line, font=font, fill=(0, 0, 0, 150))
        # Рисуем сам текст (белый)
        draw.text((x, y_offset), line, font=font, fill=(255, 255, 255, 255))
        
        y_offset += line_height
        
    return img

@bot.message_handler(content_types=['text'])
def handle_text(message):
    user_id = message.from_user.id
    if user_id not in user_data:
        bot.reply_to(message, "Сначала пришли фото.")
        return
    
    text = message.text.strip()
    photo_path = user_data[user_id]['photo_path']
    bot.send_message(user_id, "Создаю красивый дизайн... ⏳")
    
    try:
        upload_result = cloudinary.uploader.upload(photo_path)
        public_id = upload_result['public_id']
        
        # --- ВАРИАНТ 1: С мазком (фон генерирует Cloudinary) ---
        # ВАЖНО: Здесь мы НЕ передаем текст в Cloudinary, только мазок!
        v1_transformation = [
            {'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'},
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'south', 'y': 350, 'width': 950, 'crop': 'scale'
            }
        ]
        
        # --- ВАРИАНТ 2: Просто фото с градиентом внизу ---
        v2_transformation = [
            {'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'},
            # Накладываем черную плашку-градиент
            {'overlay': 'gradient_black', 'effect': 'colorize:100,co_rgb:000000', 'opacity': 60, 'gravity': 'south', 'width': 1080, 'height': 800, 'crop': 'scale'}
        ]
        
        url1, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v1_transformation, secure=True)
        url2, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v2_transformation, secure=True)
        
        # Скачиваем фоны и накладываем текст с помощью Python
        res1 = requests.get(url1, timeout=20)
        res2 = requests.get(url2, timeout=20)
        
        # Рисуем текст
        img1 = draw_text_on_image(res1.content, text)
        img2 = draw_text_on_image(res2.content, text)
        
        # Отправляем в Telegram
        bot.send_photo(user_id, io.BytesIO(img1.tobytes()), caption="Вариант 1: С мазком")
        time.sleep(1)
        bot.send_photo(user_id, io.BytesIO(img2.tobytes()), caption="Вариант 2: С затемнением")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")
    
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
