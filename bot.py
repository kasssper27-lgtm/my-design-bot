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
import textwrap

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET")
)

bot = telebot.TeleBot(BOT_TOKEN)
user_data = {}

# Скачиваем правильный (статичный) шрифт при запуске
FONT_PATH = "PlayfairDisplay-Regular.ttf"
if not os.path.exists(FONT_PATH):
    font_url = "https://github.com/google/fonts/raw/main/ofl/playfairdisplay/PlayfairDisplay-Regular.ttf"
    r = requests.get(font_url)
    with open(FONT_PATH, 'wb') as f:
        f.write(r.content)

@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(message, "Привет! Пришли мне фото, а затем любой текст (любой длины). Сделаю красивый дизайн.")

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
def draw_text_on_image(image_bytes, text):
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    except Exception as e:
        raise Exception("Ошибка загрузки фона из Cloudinary. Проверьте ID мазка.")

    draw = ImageDraw.Draw(img)
    width, height = img.size
    
    # Умный подбор размера шрифта
    # Если текст длинный, начинаем с 65pt, если короткий - со 110pt
    if len(text) > 150:
        font_size = 50
    elif len(text) > 80:
        font_size = 65
    else:
        font_size = 110
        
    font = ImageFont.truetype(FONT_PATH, font_size)
    
    # Автоматический перенос строк (зависит от размера шрифта)
    # Мы считаем, сколько символов влезет в 90% ширины экрана
    avg_char_width = font_size * 0.55
    max_chars_per_line = int((width * 0.9) / avg_char_width)
    
    lines = textwrap.wrap(text, width=max_chars_per_line)
    
    # Вычисляем высоту текста
    line_height = font_size * 1.3
    total_text_height = len(lines) * line_height
    
    # Ставим текст внизу, отступая 150 пикселей от нижнего края (безопасная зона)
    y_offset = height - total_text_height - 150
    
    for line in lines:
        # Центрируем каждую строку
        bbox = draw.textbbox((0, 0), line, font=font)
        line_width = bbox[2] - bbox[0]
        x = (width - line_width) / 2
        
        # Рисуем тень (черный текст со смещением)
        draw.text((x+3, y_offset+3), line, font=font, fill=(0, 0, 0, 180))
        # Рисуем сам текст (белый)
        draw.text((x, y_offset), line, font=font, fill=(255, 255, 255, 255))
        
        y_offset += line_height
        
    # Сохраняем в буфер, чтобы отправить в Телеграм
    bio = io.BytesIO()
    bio.name = 'result.png'
    img.save(bio, 'PNG')
    bio.seek(0)
    return bio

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
        v1_transformation = [
            {'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'},
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'south', 'y': 350, 'width': 950, 'crop': 'scale'
            }
        ]
        
        # --- ВАРИАНТ 2: С плавным затемнением внизу (исправлено) ---
        v2_transformation = [
            {'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'},
            # Берем само фото и делаем его низ черным и полупрозрачным
            {'overlay': public_id, 'width': 1080, 'height': 800, 'crop': 'scale', 'effect': 'colorize:100,co_rgb:000000', 'opacity': 50, 'gravity': 'south'}
        ]
        
        # Получаем ссылки на чистые фоны (без текста)
        url1, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v1_transformation, secure=True)
        url2, _ = cloudinary.utils.cloudinary_url(public_id, transformation=v2_transformation, secure=True)
        
        # Скачиваем фоны
        res1 = requests.get(url1, timeout=20)
        res2 = requests.get(url2, timeout=20)
        
        # Накладываем текст через Python (Pillow)
        img1_buffer = draw_text_on_image(res1.content, text)
        img2_buffer = draw_text_on_image(res2.content, text)
        
        # Отправляем в Telegram
        bot.send_photo(user_id, img1_buffer, caption="Вариант 1: С мазком")
        time.sleep(1)
        bot.send_photo(user_id, img2_buffer, caption="Вариант 2: С плавным затемнением")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")
    
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
