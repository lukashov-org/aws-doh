from typing import Optional, List, Dict

class Rules:
    def __init__(self):
        self.allow_exact: set = set()
        self.allow_suffix: List[str] = []
        self.allow_all: bool = False
        self.block_exact: set = set()
        self.block_suffix: List[str] = []
        self.block_all: bool = False
        self.redirects: Dict[str, str] = {}
        self.redirect_all_target: Optional[str] = None
        self.block_ips: set = set()
