import asyncio
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram import F
import requests

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Bot tokens and chat ID
BOT_A_TOKEN = "8026924012:AAFkVrYUFOGI_Ht3szQkgr4QOJkBJJSARjQ"  # Your user bot token
BOT_B_TOKEN = "8264692714:AAFwZrOnKA_YlYaeIiGNtTJxdwjkmlyx1qk"  # Admin bot token
BOT_B_CHAT_ID = "1986707538"  # Admin chat id

# Initialize bot and dispatcher
bot = Bot(token=BOT_A_TOKEN)
dp = Dispatcher()

# Store user data and state
user_data = {}
user_steps = {}


@dp.message(Command("start"))
async def start(message: types.Message):
    user_id = message.from_user.id
    user_data[user_id] = {}
    user_steps[user_id] = "interested"

    # Fixed keyboard markup creation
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
    
    # Check if user exists in our tracking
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

    user_steps[user_id] = "slides_option"
    
    # Fixed keyboard markup creation
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="With Slides", callback_data="with_slides"),
            InlineKeyboardButton(text="Without Slides", callback_data="without_slides")
        ]
    ])
    
    await callback.message.answer("Do you want with slides or without slides?", reply_markup=markup)
    await callback.answer()


@dp.callback_query(F.data.in_(["with_slides", "without_slides"]))
async def handle_slides(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    
    # Check if user exists in our tracking
    if user_id not in user_steps:
        await callback.message.answer("Please start over with /start")
        await callback.answer()
        return
        
    choice = callback.data

    price = "50 pounds" if choice == "with_slides" else "30 pounds"
    user_data[user_id]['price'] = price
    user_data[user_id]['option'] = choice.replace('_', ' ').title()
    user_steps[user_id] = "contact_info"

    await callback.message.answer(
        f"The price is {price}.\n\n"
        "Please write your phone number (with country code) and your eLearning email & password, separated by commas.\n\n"
        "Example:\n+44XXXXXXXXX,email@example.com,password123"
    )
    await callback.answer()


@dp.message(F.text)
async def handle_all_messages(message: types.Message):
    user_id = message.from_user.id
    
    # Only process as contact info if user is in the correct step
    if user_steps.get(user_id) == "contact_info":
        await handle_contact_info(message)
    elif not message.text.startswith('/'):
        # If user sends random message, guide them to start
        await message.answer("Please use /start to begin the process.")


async def handle_contact_info(message: types.Message):
    user_id = message.from_user.id
    contact_info = message.text.strip()
    
    # Basic validation
    if ',' not in contact_info or len(contact_info.split(',')) < 3:
        await message.answer(
            "❌ Invalid format. Please provide your information in this format:\n"
            "Phone,Email,Password\n\n"
            "Example:\n+44XXXXXXXXX,email@example.com,password123"
        )
        return

    user_data[user_id]['contact_info'] = contact_info

    # Prepare the message for admin
    text = (
        "📩 *New CRMS Submission*\n\n"
        f"👤 User: {message.from_user.full_name} (@{message.from_user.username or 'N/A'})\n"
        f"🆔 User ID: {user_id}\n"
        f"💰 Price: {user_data[user_id]['price']}\n"
        f"📋 Option: {user_data[user_id]['option']}\n"
        f"📞 & eLearning info: `{contact_info}`"
    )

    try:
        # Send to admin bot
        response = requests.post(
            f"https://api.telegram.org/bot{BOT_B_TOKEN}/sendMessage",
            data={
                "chat_id": BOT_B_CHAT_ID, 
                "text": text, 
                "parse_mode": "Markdown"
            }
        )
        
        if response.status_code == 200:
            await message.answer("✅ Thanks! We will contact you soon for payment.")
            logger.info(f"Successfully sent message to admin for user {user_id}")
        else:
            await message.answer("❌ There was an error processing your request. Please try again.")
            logger.error(f"Failed to send to admin: {response.text}")
            
    except Exception as e:
        await message.answer("❌ There was an error processing your request. Please try again.")
        logger.error(f"Error sending to admin: {e}")
    finally:
        # Clean up user data
        user_data.pop(user_id, None)
        user_steps.pop(user_id, None)


async def main():
    logger.info("Bot started polling...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())