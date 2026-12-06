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

# Скачиваем нужные файлы при запуске (шрифт и мазок)
FONT_PATH = "PlayfairDisplay-Regular.ttf"
BRUSH_PATH = "brush.png"

if not os.path.exists(FONT_PATH):
    font_url = "https://github.com/google/fonts/raw/main/ofl/playfairdisplay/PlayfairDisplay-Regular.ttf"
    r = requests.get(font_url)
    with open(FONT_PATH, 'wb') as f:
        f.write(r.content)

if not os.path.exists(BRUSH_PATH):
    brush_url = "https://res.cloudinary.com/ypm9egyq/image/upload/brush-stroke-panel-329639-2000.png"
    r = requests.get(brush_url)
    with open(BRUSH_PATH, 'wb') as f:
        f.write(r.content)

@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(message, "Привет! Пришли мне фото, а затем любой текст. Сделаю 2 красивых варианта.")

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    file_id = message.photo[-1].file_id
    file_info = bot.get_file(file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    
    with open(f"temp_{message.from_user.id}.jpg", 'wb') as new_file:
        new_file.write(downloaded_file)
    
    user_data[message.from_user.id] = {'photo_path': f"temp_{message.from_user.id}.jpg"}
    bot.reply_to(message, "Фото получил! Теперь пришли текст.")

def process_image(base_img, text, style="brush"):
    base_img = base_img.convert("RGBA")
    width, height = base_img.size
    
    # 1. Подготовка фона
    if style == "brush":
        brush = Image.open(BRUSH_PATH).convert("RGBA")
        # Делаем мазок шириной 90% от фото
        b_width = int(width * 0.9)
        b_height = int(brush.height * (b_width / brush.width))
        brush = brush.resize((b_width, b_height), Image.Resampling.LANCZOS)
        
        # Красим мазок в бежевый
        beige = Image.new("RGBA", brush.size, (232, 216, 195, 255))
        beige.putalpha(brush.split()[3])
        
        x = (width - b_width) // 2
        y = height - b_height - 250
        base_img.paste(beige, (x, y), beige)
        
    elif style == "gradient":
        # Рисуем плавный градиент внизу
        gradient = Image.new('L', (1, height), color=0)
        for y in range(height):
            if y > height * 0.4: # Градиент начинается с середины
                alpha = int(255 * ((y - height * 0.4) / (height * 0.6)) * 0.7)
                gradient.putpixel((0, y), alpha)
        gradient = gradient.resize(base_img.size)
        black = Image.new('RGBA', base_img.size, (0, 0, 0, 255))
        black.putalpha(gradient)
        base_img = Image.alpha_composite(base_img, black)

    # 2. Рисуем текст
    draw = ImageDraw.Draw(base_img)
    
    # Адаптивный размер шрифта
    if len(text) > 150:
        font_size = 50
    elif len(text) > 80:
        font_size = 65
    else:
        font_size = 110
        
    font = ImageFont.truetype(FONT_PATH, font_size)
    
    # Идеальный перенос строк по пикселям
    max_width = width * 0.9
    lines = []
    current_line = ""
    for word in text.split():
        test_line = current_line + word + " "
        bbox = draw.textbbox((0, 0), test_line, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current_line = test_line
        else:
            if current_line:
                lines.append(current_line.strip())
            current_line = word + " "
    if current_line:
        lines.append(current_line.strip())

    line_height = font_size * 1.3
    total_text_height = len(lines) * line_height
    
    # Позиция текста
    if style == "brush":
        # Центрируем текст ровно по мазку
        y_offset = height - 250 - (b_height / 2) - (total_text_height / 2) + (font_size / 2)
    else:
        # Для градиента ставим текст внизу с отступом
        y_offset = height - total_text_height - 150
        
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_width = bbox[2] - bbox[0]
        x = (width - line_width) / 2
        
        # Тень для читаемости
        draw.text((x+4, y_offset+4), line, font=font, fill=(0, 0, 0, 180))
        # Сам текст
        draw.text((x, y_offset), line, font=font, fill=(255, 255, 255, 255))
        y_offset += line_height

    bio = io.BytesIO()
    base_img.convert("RGB").save(bio, 'JPEG', quality=95)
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
        
        # Просим Cloudinary только обрезать фото под 9:16
        base_url, _ = cloudinary.utils.cloudinary_url(public_id, transformation=[
            {'width': 1080, 'height': 1920, 'crop': 'fill', 'gravity': 'auto'}
        ], secure=True)
        
        # Скачиваем чистое фото
        res = requests.get(base_url, timeout=20)
        res.raise_for_status()
        base_img = Image.open(io.BytesIO(res.content))
        
        # Обрабатываем и рисуем текст
        img1 = process_image(base_img.copy(), text, style="brush")
        img2 = process_image(base_img.copy(), text, style="gradient")
        
        bot.send_photo(user_id, img1, caption="Вариант 1: На мазке")
        time.sleep(1)
        bot.send_photo(user_id, img2, caption="Вариант 2: С плавным градиентом")
        
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")
    
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
