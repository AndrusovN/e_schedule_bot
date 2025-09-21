import json
import os
import telebot
from telebot import types
from datetime import datetime
import time
from dotenv import load_dotenv

# Инициализация бота
load_dotenv()
bot = telebot.TeleBot(os.getenv('BOT_API_TOKEN'))  # Замените на ваш токен

# Класс User для представления пользователя
class User:
    def __init__(self, user_id, first_name, last_name, subject, role="teacher", selected_slots=None):
        self.user_id = user_id
        self.first_name = first_name
        self.last_name = last_name
        self.subject = subject
        self.role = role
        self.selected_slots = selected_slots if selected_slots else []
    
    def to_dict(self):
        return {
            'user_id': self.user_id,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'subject': self.subject,
            'role': self.role,
            'selected_slots': self.selected_slots
        }
    
    @classmethod
    def from_dict(cls, data):
        return cls(
            data['user_id'],
            data['first_name'],
            data['last_name'],
            data['subject'],
            data.get('role', 'teacher'),
            data.get('selected_slots', [])
        )

# Функции для работы с файлами
def load_users():
    try:
        with open('users.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
            return {int(user_id): User.from_dict(user_data) for user_id, user_data in data.items()}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_users(users_dict):
    data = {str(user_id): user.to_dict() for user_id, user in users_dict.items()}
    with open('users.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def load_slots():
    try:
        with open('slots.txt', 'r', encoding='utf-8') as f:
            return [line.strip() for line in f.readlines() if line.strip()]
    except FileNotFoundError:
        return ["Слот 1", "Слот 2", "Слот 3"]  # Заглушка

def load_time_config():
    try:
        with open('time_config.json', 'r', encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {
            "allowed_start_day": 4,  # Пятница
            "allowed_end_day": 1,    # Понедельник
            "allowed_start_hour": 0,
            "allowed_end_hour": 23
        }

def load_warning_message():
    try:
        with open('warning_message.txt', 'r', encoding='utf-8') as f:
            return f.read().strip()
    except FileNotFoundError:
        return "В настоящее время выбор слотов недоступен."

def is_time_allowed():
    config = load_time_config()
    now = datetime.now()
    current_day = now.weekday()  # 0-понедельник, 6-воскресенье
    current_hour = now.hour
    
    start_day = config['allowed_start_day']
    end_day = config['allowed_end_day']
    start_hour = config['allowed_start_hour']
    end_hour = config['allowed_end_hour']
    
    # Если период переходит через воскресенье
    if start_day > end_day:
        time_ok = (current_day >= start_day or current_day <= end_day)
    else:
        time_ok = (start_day <= current_day <= end_day)
    
    hour_ok = (start_hour <= current_hour <= end_hour)
    
    return time_ok and hour_ok

# Глобальные переменные
users = load_users()
user_states = {}  # Для хранения временных данных пользователей

# Обработчики команд
@bot.message_handler(commands=['start'])
def handle_start(message):
    user_id = message.from_user.id
    
    if user_id in users:
        show_main_menu(message)
    else:
        msg = bot.send_message(message.chat.id, "Добро пожаловать! Пожалуйста, представьтесь.\nВведите ваше имя и фамилию через пробел:")
        bot.register_next_step_handler(msg, process_name_step)

def process_name_step(message):
    try:
        user_id = message.from_user.id
        parts = message.text.split()
        
        if len(parts) < 2:
            msg = bot.send_message(message.chat.id, "Пожалуйста, введите имя и фамилию через пробел:")
            bot.register_next_step_handler(msg, process_name_step)
            return
        
        first_name = parts[0]
        last_name = ' '.join(parts[1:])
        user_states[user_id] = {'first_name': first_name, 'last_name': last_name}
        
        msg = bot.send_message(message.chat.id, "Теперь введите предмет, который вы ведёте:")
        bot.register_next_step_handler(msg, process_subject_step)
    
    except Exception as e:
        bot.reply_to(message, "Произошла ошибка. Попробуйте снова.")

def process_subject_step(message):
    try:
        user_id = message.from_user.id
        subject = message.text
        
        if user_id in user_states:
            user_data = user_states[user_id]
            # Проверяем, является ли пользователь админом (по ID или другим признаком)
            role = "admin" if user_id == 228041096 else "teacher"
            
            user = User(user_id, user_data['first_name'], user_data['last_name'], subject, role)
            users[user_id] = user
            save_users(users)
            
            del user_states[user_id]
            
            bot.send_message(message.chat.id, f"Отлично, {user.first_name} {user.last_name}! Ваши данные сохранены.")
            show_main_menu(message)
    
    except Exception as e:
        bot.reply_to(message, "Произошла ошибка. Попробуйте снова.")

def show_main_menu(message):
    user_id = message.from_user.id
    if user_id not in users:
        handle_start(message)
        return
    
    user = users[user_id]
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    
    if user.role == "admin":
        markup.add(types.KeyboardButton("Выбрать слоты"))
        markup.add(types.KeyboardButton("Посмотреть выбор пользователей"))
    else:
        markup.add(types.KeyboardButton("Выбрать слоты"))
    
    bot.send_message(message.chat.id, "Выберите действие:", reply_markup=markup)

@bot.message_handler(func=lambda message: message.text == "Выбрать слоты")
def handle_select_slots(message):
    if not is_time_allowed():
        warning = load_warning_message()
        bot.send_message(message.chat.id, warning)
        return
    
    user_id = message.from_user.id
    if user_id not in users:
        handle_start(message)
        return
    
    show_slots_selection(message)

def show_slots_selection(message):
    user_id = message.from_user.id
    user = users[user_id]
    slots = load_slots()
    
    markup = types.InlineKeyboardMarkup()
    
    for i, slot in enumerate(slots):
        is_selected = str(i) in user.selected_slots
        text = f"{'✅ ' if is_selected else ''}{slot}"
        markup.add(types.InlineKeyboardButton(text, callback_data=f"slot_{i}"))
    
    markup.add(types.InlineKeyboardButton("Сохранить выбор", callback_data="save_slots"))
    
    bot.send_message(message.chat.id, "Выберите удобные слоты:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('slot_'))
def handle_slot_selection(call):
    user_id = call.from_user.id
    if user_id not in users:
        return
    
    slot_index = call.data.split('_')[1]
    user = users[user_id]
    
    if slot_index in user.selected_slots:
        user.selected_slots.remove(slot_index)
    else:
        user.selected_slots.append(slot_index)
    
    save_users(users)
    
    # Обновляем сообщение
    try:
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, 
                                    reply_markup=create_slots_markup(user))
    except:
        pass
    
    bot.answer_callback_query(call.id)

def create_slots_markup(user):
    slots = load_slots()
    markup = types.InlineKeyboardMarkup()
    
    for i, slot in enumerate(slots):
        is_selected = str(i) in user.selected_slots
        text = f"{'✅ ' if is_selected else ''}{slot}"
        markup.add(types.InlineKeyboardButton(text, callback_data=f"slot_{i}"))
    
    markup.add(types.InlineKeyboardButton("Сохранить выбор", callback_data="save_slots"))
    return markup

@bot.callback_query_handler(func=lambda call: call.data == 'save_slots')
def handle_save_slots(call):
    user_id = call.from_user.id
    if user_id not in users:
        return
    
    user = users[user_id]
    bot.send_message(call.message.chat.id, "Ваш выбор сохранён!")
    
    # Оповещаем админов
    notify_admins_about_selection(user)
    
    bot.answer_callback_query(call.id)

def notify_admins_about_selection(user):
    admins = [u for u in users.values() if u.role == "admin"]
    slots = load_slots()
    
    selected_slots_text = "\n".join([slots[int(i)] for i in user.selected_slots])
    message_text = f"Пользователь {user.first_name} {user.last_name} выбрал слоты:\n{selected_slots_text}"
    
    for admin in admins:
        try:
            bot.send_message(admin.user_id, message_text)
        except:
            pass

@bot.message_handler(func=lambda message: message.text == "Посмотреть выбор пользователей")
def handle_show_user_choices(message):
    user_id = message.from_user.id
    if user_id not in users or users[user_id].role != "admin":
        bot.send_message(message.chat.id, "У вас нет прав для этой операции.")
        return
    
    slots = load_slots()
    result = []
    
    for i, slot in enumerate(slots):
        slot_users = []
        for user in users.values():
            if str(i) in user.selected_slots:
                slot_users.append(f"{user.first_name} {user.last_name} ({user.subject})")
        
        if slot_users:
            result.append(f"{slot}:\n" + "\n".join(slot_users))
        else:
            result.append(f"{slot}: Нет выбравших")
    
    if result:
        # Разбиваем сообщение на части, если оно слишком длинное
        message_text = "\n\n".join(result)
        if len(message_text) > 4096:
            parts = [message_text[i:i+4096] for i in range(0, len(message_text), 4096)]
            for part in parts:
                bot.send_message(message.chat.id, part)
                time.sleep(1)
        else:
            bot.send_message(message.chat.id, message_text)
    else:
        bot.send_message(message.chat.id, "Пока никто не выбрал слоты.")

# Запуск бота
if __name__ == "__main__":
    print("Бот запущен...")
    bot.infinity_polling()