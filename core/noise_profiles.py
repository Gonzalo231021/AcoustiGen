NOISE_PROFILES = {
    "coffee_maker": {
        "name": "Máquina de café",
        "icon": "coffee",
        "emoji": "☕",
        "noise_level_db": 72,
        "dominant_frequencies": [80, 160, 320],
        "recommended_margin": 12,
        "wall_factor": {
            "left": 1.4,
            "right": 1.4,
            "back": 1.3,
            "top": 1.0,
            "front": 1.5,
            "bottom": 1.0,
        },
        "default_has_front": False,
        "default_has_bottom": False,
        "heat_level": "medium",
        "ventilation_top": True,
        "description": "Bomba hidráulica y resistencia de calentamiento. Emisión principal en laterales y parte trasera.",
    },
    "fan": {
        "name": "Ventilador",
        "icon": "wind",
        "emoji": "🌀",
        "noise_level_db": 55,
        "dominant_frequencies": [50, 100, 200, 400],
        "recommended_margin": 20,
        "wall_factor": {
            "left": 1.5,
            "right": 1.5,
            "back": 1.2,
            "top": 1.2,
            "front": 1.0,
            "bottom": 1.0,
        },
        "default_has_front": False,
        "default_has_bottom": False,
        "heat_level": "low",
        "ventilation_top": True,
        "description": "Ruido aerodinámico de palas. Emisión lateral y superiror. Frente y trasera necesitan flujo de aire.",
    },
    "printer": {
        "name": "Impresora",
        "icon": "printer",
        "emoji": "🖨️",
        "noise_level_db": 62,
        "dominant_frequencies": [200, 400, 800],
        "recommended_margin": 15,
        "wall_factor": {
            "left": 1.3,
            "right": 1.3,
            "back": 1.2,
            "top": 1.5,
            "front": 1.2,
            "bottom": 1.0,
        },
        "default_has_front": False,
        "default_has_bottom": False,
        "heat_level": "medium",
        "ventilation_top": True,
        "description": "Motor de arrastre y cabezal. Emisión superior y frontal. Acceso frontal para papel.",
    },
    "mini_pc": {
        "name": "Mini PC / NUC",
        "icon": "cpu",
        "emoji": "💻",
        "noise_level_db": 42,
        "dominant_frequencies": [400, 800, 1600],
        "recommended_margin": 25,
        "wall_factor": {
            "left": 1.3,
            "right": 1.3,
            "back": 1.5,
            "top": 1.2,
            "front": 1.0,
            "bottom": 1.0,
        },
        "default_has_front": False,
        "default_has_bottom": False,
        "heat_level": "high",
        "ventilation_top": True,
        "description": "Ventilador CPU de alta frecuencia. Emisión trasera y lateral. Requiere buena ventilación.",
    },
    "air_purifier": {
        "name": "Purificador de aire",
        "icon": "wind",
        "emoji": "💨",
        "noise_level_db": 58,
        "dominant_frequencies": [100, 200, 500],
        "recommended_margin": 30,
        "wall_factor": {
            "left": 1.3,
            "right": 1.3,
            "back": 1.3,
            "top": 1.0,
            "front": 1.3,
            "bottom": 1.0,
        },
        "default_has_front": False,
        "default_has_bottom": False,
        "heat_level": "low",
        "ventilation_top": True,
        "description": "Ventilador radial. Emisión uniforme en todos los lados. Salida de aire por la parte superior.",
    },
    "custom": {
        "name": "Objeto personalizado",
        "icon": "box",
        "emoji": "📦",
        "noise_level_db": 65,
        "dominant_frequencies": [200, 400, 800],
        "recommended_margin": 15,
        "wall_factor": {
            "left": 1.2,
            "right": 1.2,
            "back": 1.2,
            "top": 1.0,
            "front": 1.2,
            "bottom": 1.0,
        },
        "default_has_front": False,
        "default_has_bottom": False,
        "heat_level": "medium",
        "ventilation_top": True,
        "description": "Perfil genérico. Ajusta las dimensiones y opciones según tu objeto.",
    },
}


def estimate_noise_reduction(wall_thickness_mm: float, profile: dict, double_wall: bool = False) -> dict:
    """
    Rough estimate of noise reduction based on mass law.
    PLA density ~1.24 g/cm3. Mass law: ~20*log10(m*f) - 47 dB (simplified).
    A 4mm PLA wall ~= 5 kg/m2 surface density -> ~12-15 dB at 500Hz.
    Double wall with air gap adds 8-12 dB via decoupled transmission path.
    """
    surface_density = wall_thickness_mm * 0.1 * 1.24  # kg/m2
    freqs = profile["dominant_frequencies"]

    reductions = []
    for f in freqs:
        r = max(0, 20 * (0.5 * (surface_density ** 0.5)) + (f / 200) * 1.5)
        r = min(r, 22)
        reductions.append(r)

    base = sum(reductions) / len(reductions)
    foam_bonus = 3.5

    if double_wall:
        base = min(base * 1.55 + 5, 28)
        foam_bonus = 5.0

    return {
        "min_db": round(base * 0.6, 1),
        "max_db": round(base + foam_bonus, 1),
        "double_wall": double_wall,
        "note": (
            "Doble pared + espuma acústica: aislamiento significativamente mejorado."
            if double_wall else
            f"Con espuma acústica interior se suman ~{foam_bonus} dB adicionales."
        ),
        "per_frequency": {
            str(f): round(r, 1) for f, r in zip(freqs, reductions)
        },
    }
