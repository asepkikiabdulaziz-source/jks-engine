"""
Structured Logging Configuration
Replaces print() statements with proper logging
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path
from app.core.config import settings


def setup_logger(name: str = "jks_api") -> logging.Logger:
    """
    Setup structured logger with console and file handlers
    
    Args:
        name: Logger name (default: 'jks_api')
    
    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    
    # Prevent duplicate handlers if logger already configured
    if logger.handlers:
        return logger
    
    # Set log level from config
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logger.setLevel(log_level)
    
    # Suppress passlib's bcrypt version detection warning (known issue, non-critical)
    # This warning occurs because passlib tries to read bcrypt.__about__.__version__
    # but newer bcrypt versions don't have __about__ attribute
    passlib_logger = logging.getLogger("passlib")
    passlib_logger.setLevel(logging.ERROR)  # Only show errors, suppress warnings
    
    # Create logs directory if it doesn't exist
    log_file_path = Path(settings.log_file)
    log_file_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Log format
    detailed_format = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    simple_format = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    
    # Console Handler (stdout)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)
    console_handler.setFormatter(simple_format)
    logger.addHandler(console_handler)
    
    # File Handler (with rotation)
    # Rotate at 10MB, keep 5 backup files
    file_handler = RotatingFileHandler(
        settings.log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(log_level)
    file_handler.setFormatter(detailed_format)
    logger.addHandler(file_handler)
    
    # Log startup message
    logger.info(f"Logger initialized - Level: {settings.log_level}, File: {settings.log_file}")
    
    return logger


# Global logger instance
logger = setup_logger()

# Convenience functions for common log levels
def log_info(message: str, **kwargs):
    """Log info message"""
    logger.info(message, **kwargs)

def log_warning(message: str, **kwargs):
    """Log warning message"""
    logger.warning(message, **kwargs)

def log_error(message: str, exc_info: bool = False, **kwargs):
    """Log error message with optional exception info"""
    logger.error(message, exc_info=exc_info, **kwargs)

def log_debug(message: str, **kwargs):
    """Log debug message"""
    logger.debug(message, **kwargs)

