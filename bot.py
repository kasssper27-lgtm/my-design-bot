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
    bot.reply_to(message, "Привет! Пришли мне фото, которое нужно оформить в формат Stories.")

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    file_id = message.photo[-1].file_id
    file_info = bot.get_file(file_id)
    downloaded_file = bot.download_file(file_info.file_path)
    
    with open(f"temp_{message.from_user.id}.jpg", 'wb') as new_file:
        new_file.write(downloaded_file)
    
    user_data[message.from_user.id] = {'photo_path': f"temp_{message.from_user.id}.jpg"}
    bot.reply_to(message, "Фото получил! Теперь пришли текст, который нужно наложить.")

@bot.message_handler(content_types=['text'])
def handle_text(message):
    user_id = message.from_user.id
    if user_id not in user_data:
        bot.reply_to(message, "Сначала пришли фото.")
        return
    
    text = message.text
    photo_path = user_data[user_id]['photo_path']
    bot.send_message(user_id, "Анализирую фото с помощью ИИ... ⏳")
    
    # 1. Отправляем запрос в Gemini API
    with open(photo_path, "rb") as f:
        image_bytes = f.read()
    image_b64 = base64.b64encode(image_bytes).decode("ascii")
    
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key={GEMINI_API_KEY}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [{
            "parts": [
                {"text": f"Ты профессиональный дизайнер. Кратко (в 2-3 предложениях) опиши, как лучше наложить текст «{text}» на это фото."},
                {"inline_data": {"mime_type": "image/jpeg", "data": image_b64}}
            ]
        }]
    }
    
    analysis_text = None
    max_retries = 3
    retry_delay = 2
    
    for attempt in range(max_retries):
        try:
            response = requests.post(url, headers=headers, json=payload)
            if response.status_code in [503, 429]:
                time.sleep(retry_delay)
                retry_delay *= 2
                continue
            response.raise_for_status()
            gemini_result = response.json()
            analysis_text = gemini_result['candidates'][0]['content']['parts'][0]['text']
            break
        except requests.exceptions.RequestException:
            time.sleep(retry_delay)
            retry_delay *= 2

    if analysis_text:
        bot.reply_to(message, f"🤖 Совет от ИИ:\n\n{analysis_text}\n\nГенерирую картинку...")
    
    # 2. НАКЛАДЫВАЕМ ГРАФИКУ И ТЕКСТ (ФОРМАТ STORIES)
    try:
        upload_result = cloudinary.uploader.upload(photo_path)
        public_id = upload_result['public_id']
        
        transformation = [
            # ШАГ 1: Подгоняем фото под 9:16 (1080x1920), умное кадрирование
            {
                'width': 1080, 
                'height': 1920, 
                'crop': 'fill', 
                'gravity': 'auto' # ИИ сам найдет лицо и отцентрирует
            },
            
            # ШАГ 2: Накладываем мазок (прижимаем к низу)
            {
                'overlay': 'brush-stroke-panel-329639-2000',
                'effect': 'colorize:100,co_rgb:E8D8C3', 
                'gravity': 'south', 
                'y': 350,          # Поднимаем мазок выше (отступ от низа в пикселях)
                'width': 0.8       # Ширина мазка (80% от ширины сторис)
            },
            
            # ШАГ 3: Накладываем текст поверх мазка
            {
                'overlay': {
                    'font_family': "Arial", 
                    'font_size': 100, # Крупный шрифт для формата 1080x1920
                    'text': text
                },
                'color': 'white', 
                'width': 0.7,        # Ограничиваем ширину текста
                'crop': 'fit',
                'gravity': 'south', 
                'y': 400             # Текст чуть выше мазка
            }
        ]
        
        result_url, _ = cloudinary.utils.cloudinary_url(public_id, transformation=transformation)
        bot.send_photo(user_id, result_url, caption="Готово! Скачай и выкладывай в сторис.")
    except Exception as e:
        bot.reply_to(message, f"Ошибка наложения: {e}")
    
    # Очистка временных файлов
    if os.path.exists(photo_path):
        os.remove(photo_path)
    del user_data[user_id]

if __name__ == '__main__':
    print("Бот запущен!")
    bot.infinity_polling()
