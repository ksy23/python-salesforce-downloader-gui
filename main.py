"""
Salesforce Document Downloader GUI Application

A Python-based GUI application for downloading documents and attachments
from Salesforce ContentVersion and Attachments objects.
"""

import customtkinter as ctk
from config.settings import APPEARANCE_MODE, COLOR_THEME, WINDOW_TITLE
from gui.app import App


def main():
    """Main entry point for the application."""
    # Set CustomTkinter appearance
    ctk.set_appearance_mode(APPEARANCE_MODE)
    ctk.set_default_color_theme(COLOR_THEME)
    
    # Create and run the application
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()

