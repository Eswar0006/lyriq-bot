import discord
import os
import re
import logging
import requests
from bs4 import BeautifulSoup
from discord.ext import commands
from dotenv import load_dotenv

# --- Configuration ---
load_dotenv()
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

if DISCORD_TOKEN is None:
    print("Error: DISCORD_TOKEN not found. Check your .env file.")
    exit()

# --- Bot Setup ---
intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True

bot = commands.Bot(command_prefix="/", intents=intents)

# --- Constants ---
MAX_LYRICS_LENGTH = 1900
MAX_LYRICS_LINES = 50

# --- Helper Functions ---
def search_and_scrape_lyrics(query):
    """
    Search and scrape lyrics from Tamil2Lyrics.com.
    Handles the standard URL format: https://www.tamil2lyrics.com/lyrics/[song-name]-lyrics/
    """
    try:
        # Step 1: Use the site's search feature
        # Using a slightly improved query for more accurate results
        search_query = query.lower().replace(' ', '+')
        search_url = f"https://www.tamil2lyrics.com/?s={search_query}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Referer': 'https://www.tamil2lyrics.com/'
        }
        
        response = requests.get(search_url, headers=headers, timeout=10)
        if response.status_code != 200:
            return None
            
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Step 2: Find the first song link in the search results
        # Tamil2Lyrics often uses .post-thumb a or h2.entry-title a in search results
        # But a more reliable way is to just find the first link containing '/lyrics/'
        # and containing at least some parts of the query
        all_links = soup.find_all('a', href=True)
        song_link = None
        
        query_parts = [p for p in query.lower().split() if len(p) > 2]
        
        for link_element in all_links:
            href = link_element.get('href', '').lower()
            if '/lyrics/' in href and not href.endswith('/lyrics/'):
                # Try to check if it's a good match
                if any(part in href for part in query_parts):
                    song_link = link_element
                    break
                    
        # If no smart match, just take the first lyric link found
        if not song_link:
            for link_element in all_links:
                href = link_element.get('href', '').lower()
                if '/lyrics/' in href and not href.endswith('/lyrics/'):
                    song_link = link_element
                    break
        
        if not song_link:
            return None
        
        full_url = song_link['href']
        # If it's a relative URL
        if not full_url.startswith('http'):
            full_url = f"https://www.tamil2lyrics.com{full_url}"

        # Step 3: Scrape lyrics from the song page
        lyrics_response = requests.get(full_url, headers=headers, timeout=10)
        if lyrics_response.status_code != 200:
            return None
            
        lyrics_soup = BeautifulSoup(lyrics_response.text, 'html.parser')
        
        # The site has specific IDs for Tamil and English content
        # We only want Tanglish/English lyrics as per user request
        english_lyrics = lyrics_soup.find('div', id='English')
        
        output = f"**Source:** <{full_url}>\n\n"
        found = False
        
        if english_lyrics:
            # We get the text and normalize the spacing to make it compact for Discord
            # This removes all empty extra lines while keeping the lyrics clear
            raw_text = english_lyrics.get_text(separator='\n')
            lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
            text = '\n'.join(lines)
            
            if text:
                output += text
                found = True
            
        if not found:
            # Fallback if no specific #English ID but contents exist
            # This might pull Tamil, but we try to avoid it by checking the main section if #English is missing
            main_content = lyrics_soup.select_one('.post-content, #lyrics-content')
            if main_content:
                # If there's no #English, we take the general content but label it clearly
                return f"**Source:** <{full_url}>\n\n" + main_content.get_text(separator='\n').strip()
            return None
            
        return output
        
    except Exception as e:
        logging.error(f"Scrape failed: {e}")
        return None

async def send_lyrics(ctx_or_channel, song_name):
    """Fetches lyrics using the fallback scraper."""
    try:
        await ctx_or_channel.send(f"Searching for lyrics: **{song_name}**...")
        
        # Pull lyrics using your fallback method
        lyrics = search_and_scrape_lyrics(song_name)
        
        if not lyrics:
            await ctx_or_channel.send("Could not find lyrics for that song.")
            return

        # Handle long lyrics by chunking properly by line
        if len(lyrics) > MAX_LYRICS_LENGTH:
            lines = lyrics.split('\n')
            current_chunk = ""
            for line in lines:
                if len(current_chunk) + len(line) + 1 > MAX_LYRICS_LENGTH:
                    await ctx_or_channel.send(current_chunk)
                    current_chunk = ""
                current_chunk += line + '\n'
            
            if current_chunk:
                await ctx_or_channel.send(current_chunk)
        else:
            await ctx_or_channel.send(lyrics)

    except Exception as e:
        logging.error(f"Error in send_lyrics: {e}")
        await ctx_or_channel.send("An error occurred while fetching lyrics.")

@bot.command()
async def lyrics(ctx, *, song: str):
    await send_lyrics(ctx, song)

bot.run(DISCORD_TOKEN)
