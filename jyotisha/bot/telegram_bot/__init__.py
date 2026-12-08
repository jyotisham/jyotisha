import asyncio

import telegram
from telegram.constants import MessageLimit

from jyotisha.bot import get_panchaanga_messages


async def _send_messages(token, chat_id, messages):
  bot = telegram.Bot(token=token)
  async with bot:
    for i, md in enumerate(messages):
      await bot.send_message(chat_id=chat_id, text=md)
      if i < len(messages) - 1:
        await asyncio.sleep(0.5)


def send_panchaanga(city, channel_id, token, computation_system_str, date_str=None, next_day=False, dry_run=False):
  messages = get_panchaanga_messages(
    city, computation_system_str, date_str, next_day, max_length=MessageLimit.MAX_TEXT_LENGTH)
  if not dry_run:
    asyncio.run(_send_messages(token=token, chat_id="-" + channel_id, messages=messages))


