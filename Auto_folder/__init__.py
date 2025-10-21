import pkgutil
__path__ = pkgutil.extend_path(__path__, __name__)

# Exposing the main automation functions at the package level
from .first_icegate import run_first_icegate_automation
from .second_icegate import run_second_icegate_automation
from .Third_ebrc import run_third_ebrc_automation
