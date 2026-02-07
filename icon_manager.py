import os
from PIL import Image, ImageTk


class IconManager:
    """Gerenciador de ícones para a aplicação"""
    
    _icons_cache = {}
    ICONS_PATH = "assets/icons_lib"
    
    @staticmethod
    def load_icon(icon_path, size=16):
        """
        Carrega um ícone da biblioteca
        
        Args:
            icon_path: Caminho relativo (ex: "win7/24.png" ou "MSN/100.png")
            size: Tamanho do ícone em pixels para redimensionar
        
        Returns:
            PhotoImage ou None se não encontrado
        """
        cache_key = f"{icon_path}_{size}"
        
        # Verificar cache
        if cache_key in IconManager._icons_cache:
            return IconManager._icons_cache[cache_key]
        
        # Construir caminho completo
        full_path = os.path.join(IconManager.ICONS_PATH, icon_path)
        
        if not os.path.exists(full_path):
            print(f"Ícone não encontrado: {full_path}")
            return None
        
        try:
            # Carregar e redimensionar
            img = Image.open(full_path)
            img = img.resize((size, size), Image.Resampling.LANCZOS)
            
            # Converter para PhotoImage
            photo = ImageTk.PhotoImage(img)
            
            # Guardar no cache
            IconManager._icons_cache[cache_key] = photo
            
            return photo
        except Exception as e:
            print(f"Erro ao carregar ícone {icon_path}: {e}")
            return None
    
    @staticmethod
    def list_all_icons():
        """Retorna lista de todos os ícones disponíveis com caminho completo"""
        if not os.path.exists(IconManager.ICONS_PATH):
            return []
        
        icons = []
        for root, dirs, files in os.walk(IconManager.ICONS_PATH):
            for filename in sorted(files):
                if filename.endswith((".png", ".jpg", ".gif", ".bmp")):
                    full_path = os.path.join(root, filename)
                    relative_path = os.path.relpath(full_path, IconManager.ICONS_PATH)
                    icons.append(relative_path)
        
        return icons
    
    @staticmethod
    def clear_cache():
        """Limpa o cache de ícones"""
        IconManager._icons_cache.clear()
