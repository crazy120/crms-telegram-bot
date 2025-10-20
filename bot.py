import os
import asyncio
import logging
import re
from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram import F
import requests
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Get tokens from environment variables (for security)
BOT_A_TOKEN = os.getenv("BOT_A_TOKEN")
BOT_B_TOKEN = os.getenv("BOT_B_TOKEN") 
BOT_B_CHAT_ID = os.getenv("BOT_B_CHAT_ID")

# Validate environment variables
if not all([BOT_A_TOKEN, BOT_B_TOKEN, BOT_B_CHAT_ID]):
    logger.error("Missing environment variables! Please set BOT_A_TOKEN, BOT_B_TOKEN, and BOT_B_CHAT_ID")
    exit(1)

# Initialize bot and dispatcher
bot = Bot(token=BOT_A_TOKEN)
dp = Dispatcher()

# Store user data and state
user_data = {}
user_steps = {}

# Validation patterns
PHONE_PATTERN = re.compile(r'^\+?[1-9]\d{1,14}$')

class UserStatus:
    INTERESTED = "interested"
    SLIDES_OPTION = "slides_option"
    CONTACT_INFO = "contact_info"
    CONFIRMATION = "confirmation"

@dp.message(Command("start"))
async def start(message: types.Message):
    user_id = message.from_user.id
    user_data[user_id] = {
        'created_at': datetime.now().isoformat(),
        'username': message.from_user.username,
        'full_name': message.from_user.full_name
    }
    user_steps[user_id] = UserStatus.INTERESTED

    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Yes", callback_data="yes"),
            InlineKeyboardButton(text="❌ No", callback_data="no")
        ]
    ])
    
    await message.answer("Are you interested to pass CRMS?", reply_markup=markup)

@dp.callback_query(F.data.in_(["yes", "no"]))
async def handle_interest(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in user_steps:
        await callback.message.answer("Please start over with /start")
        await callback.answer()
        return
        
    choice = callback.data

    if choice == "no":
        await callback.message.answer("Ok, bye! Click /start to try again.")
        user_data.pop(user_id, None)
        user_steps.pop(user_id, None)
        await callback.answer()
        return

    user_steps[user_id] = UserStatus.SLIDES_OPTION
    
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="With Slides - 50£", callback_data="with_slides"),
            InlineKeyboardButton(text="Without Slides - 30£", callback_data="without_slides")
        ]
    ])
    
    await callback.message.answer("Choose your option:", reply_markup=markup)
    await callback.answer()

@dp.callback_query(F.data.in_(["with_slides", "without_slides"]))
async def handle_slides(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if user_id not in user_steps:
        await callback.message.answer("Please start over with /start")
        await callback.answer()
        return
        
    choice = callback.data

    price = "50 pounds" if choice == "with_slides" else "30 pounds"
    user_data[user_id]['price'] = price
    user_data[user_id]['option'] = choice.replace('_', ' ').title()
    user_steps[user_id] = UserStatus.CONTACT_INFO

    await callback.message.answer(
        f"💰 Price: {price}\n\n"
        "Please provide your information in this format:\n"
        "📱 Phone, 🔑 Crewcode, 🔒 Password\n\n"
        "Example:\n"
        "+441234567890,CRMS12345,mypassword123\n\n"
        "⚠️ Make sure to use your correct crewcode and password."
    )
    await callback.answer()

async def validate_contact_info(contact_info: str) -> dict:
    """Validate contact information and return errors if any"""
    errors = []
    
    parts = [part.strip() for part in contact_info.split(',')]
    
    if len(parts) < 3:
        return {"valid": False, "errors": ["Please provide all three fields: Phone, Crewcode, and Password"]}
    
    phone, crewcode, password = parts[0], parts[1], parts[2]
    
    # Validate phone
    if not PHONE_PATTERN.match(phone.replace(' ', '').replace('-', '')):
        errors.append("❌ Invalid phone number format. Use international format: +441234567890")
    
    # Validate crewcode (minimal validation)
    if len(crewcode) < 3:
        errors.append("❌ Crewcode seems too short")
    
    # Validate password
    if len(password) < 4:
        errors.append("❌ Password seems too short")
    
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "phone": phone,
        "crewcode": crewcode,
        "password": password
    }

@dp.message(F.text)
async def handle_all_messages(message: types.Message):
    user_id = message.from_user.id
    
    if user_steps.get(user_id) == UserStatus.CONTACT_INFO:
        await handle_contact_info_input(message)
    elif not message.text.startswith('/'):
        await message.answer("Please use /start to begin the process.")

async def handle_contact_info_input(message: types.Message):
    user_id = message.from_user.id
    contact_info = message.text.strip()
    
    validation = await validate_contact_info(contact_info)
    
    if not validation["valid"]:
        error_message = "Please correct the following errors:\n\n" + "\n".join(validation["errors"])
        error_message += "\n\nPlease send your information again:"
        await message.answer(error_message)
        return
    
    user_data[user_id].update({
        'phone': validation["phone"],
        'crewcode': validation["crewcode"],
        'password': validation["password"],
        'submitted_at': datetime.now().isoformat()
    })
    
    user_steps[user_id] = UserStatus.CONFIRMATION
    
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Confirm", callback_data="confirm_submission"),
            InlineKeyboardButton(text="❌ Cancel", callback_data="cancel_submission")
        ]
    ])
    
    confirmation_text = (
        "📋 Please confirm your information:\n\n"
        f"💰 Price: {user_data[user_id]['price']}\n"
        f"📱 Phone: {validation['phone']}\n"
        f"🔑 Crewcode: {validation['crewcode']}\n"
        f"🔒 Password: {'*' * len(validation['password'])}\n\n"
        "⚠️ Make sure everything is correct before confirming!"
    )
    
    await message.answer(confirmation_text, reply_markup=markup)

@dp.callback_query(F.data.in_(["confirm_submission", "cancel_submission"]))
async def handle_confirmation(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    if callback.data == "cancel_submission":
        await callback.message.answer("Submission cancelled. Use /start to begin again.")
        user_data.pop(user_id, None)
        user_steps.pop(user_id, None)
        await callback.answer()
        return
    
    await send_to_admin(user_id, callback.message)
    await callback.answer()

async def send_to_admin(user_id: int, message: types.Message):
    user_info = user_data[user_id]
    
    text = (
        "🆕 *NEW ORDER RECEIVED*\n\n"
        f"👤 *User:* {user_info['full_name']} (@{user_info['username'] or 'No username'})\n"
        f"🆔 *User ID:* `{user_id}`\n"
        f"⏰ *Submitted:* {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"💰 *Package:* {user_info['price']}\n"
        f"📦 *Option:* {user_info['option']}\n"
        f"📱 *Phone:* `{user_info['phone']}`\n"
        f"🔑 *Crewcode:* `{user_info['crewcode']}`\n"
        f"🔒 *Password:* `{user_info['password']}`\n"
    )
    
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{BOT_B_TOKEN}/sendMessage",
            data={
                "chat_id": BOT_B_CHAT_ID, 
                "text": text, 
                "parse_mode": "Markdown"
            }
        )
        
        if response.status_code == 200:
            await message.answer(
                "✅ Thank you! Your information has been submitted successfully.\n\n"
                "We will contact you shortly for payment details and next steps."
            )
            logger.info(f"Successfully sent submission to admin for user {user_id}")
        else:
            await message.answer("❌ There was an error processing your submission. Please try again.")
            logger.error(f"Failed to send to admin: {response.text}")
            
    except Exception as e:
        await message.answer("❌ There was an error processing your submission. Please try again.")
        logger.error(f"Error sending to admin: e")
    finally:
        user_data.pop(user_id, None)
        user_steps.pop(user_id, None)

async def main():
    logger.info("Bot started polling on Render...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())