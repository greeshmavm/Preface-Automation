"""
Custom exceptions for automation workflows
Each exception carries:
- section: Where it failed (e.g., "Login", "Data Extraction - Scheme 3")
- user_message: Clear message for UI
- technical_details: For logging/debugging
"""

class AutomationException(Exception):
    """Base exception for all automation errors"""
    def __init__(self, section: str, user_message: str, technical_details: str = ""):
        self.section = section
        self.user_message = user_message
        self.technical_details = technical_details
        super().__init__(f"[{section}] {user_message}")
    
    def get_formatted_message(self):
        """Format for UI display"""
        return f"❌ Failed at: {self.section}\n💬 {self.user_message}"
    
    def get_log_data(self):
        """Format for backend logging"""
        return {
            "section": self.section,
            "message": self.user_message,
            "technical_details": self.technical_details,
            "error_type": self.__class__.__name__
        }


# Specific exception types
class NetworkException(AutomationException):
    """Network/timeout related errors"""
    pass


class ElementNotFoundException(AutomationException):
    """Element not found or not interactable"""
    pass


class PageLoadException(AutomationException):
    """Page loading issues"""
    pass


class LoginException(AutomationException):
    """Login specific errors"""
    pass


class DataExtractionException(AutomationException):
    """Data extraction errors"""
    pass


class APIException(AutomationException):
    """API submission errors"""
    pass


class UnexpectedStateException(AutomationException):
    """Unexpected page state or UI changes"""
    pass