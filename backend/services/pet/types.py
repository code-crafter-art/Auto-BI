"""
🐾 数据精灵宠物系统 - 类型定义
数据世界里的小精灵，陪伴你完成每一次数据分析！
"""
from enum import Enum
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime


class PetType(str, Enum):
    """宠物类型 - 不同类型的数字精灵"""
    PIXEL_FOX = "pixel_fox"      # 像素狐狸 🦊 - 数据库优化精灵
    DATA_CAT = "data_cat"        # 数据猫 🐱 - SQL 小能手
    ALGORITHM_DOG = "algo_dog"   # 算法狗 🐕 - 模型训练专家
    NEON_BIRD = "neon_bird"      # 霓虹鸟 🐦 - 可视化大师
    CRYSTAL_TURTLE = "crystal_turtle"  # 水晶龟 🐢 - 数据洞察
    STAR_BUNNY = "star_bunny"     # 星空兔 🐰 - 统计小能手


class PetMood(str, Enum):
    """宠物心情状态"""
    HAPPY = "happy"         # 😊 开心 - 分析更高效
    EXCITED = "excited"     # 🤩 兴奋 - 产出优质洞察
    SLEEPY = "sleepy"       # 😴 困了 - 需要休息
    HUNGRY = "hungry"       # 🍖 饿了 - 喂食时间
    CURIOUS = "curious"     # 🤔 好奇 - 想要探索数据
    MYSTERIOUS = "mysterious"  # 🔮 神秘 - 可能有惊喜


class PetAction(str, Enum):
    """可执行的互动操作"""
    FEED = "feed"           # 喂食
    PET = "pet"             # 抚摸
    PLAY = "play"           # 玩耍
    TRAIN = "train"         # 训练（分析数据后）
    SLEEP = "sleep"         # 休息


class PetEvolution(str, Enum):
    """进化阶段"""
    EGG = "egg"             # 🥚 蛋 - 初始阶段
    BABY = "baby"           # 👶 幼年期
    JUVENILE = "juvenile"   # 🧒 成长期
    ADULT = "adult"         # 🦊 成熟期
    MASTER = "master"       # ✨ 大师形态（稀有）


@dataclass
class PetStats:
    """宠物属性数值"""
    level: int = 1
    experience: int = 0
    max_experience: int = 100

    # 基础属性
    happiness: int = 80      # 开心值 0-100
    energy: int = 100        # 能量值 0-100
    intelligence: int = 10   # 智力值（影响分析质量加成）
    friendship: int = 0      # 亲密度

    # 统计数据
    total_analyses: int = 0  # 陪伴完成的分析次数
    total_feeds: int = 0     # 喂食次数
    total_plays: int = 0     # 玩耍次数

    # 特殊技能
    unlocked_skills: list[str] = field(default_factory=lambda: ["快速检索"])

    # 装饰道具
    accessories: list[str] = field(default_factory=list)


@dataclass
class DataPet:
    """数据精灵 - 你的专属分析伙伴"""
    user_id: int
    name: str
    pet_type: PetType = PetType.PIXEL_FOX
    evolution: PetEvolution = PetEvolution.EGG

    stats: PetStats = field(default_factory=PetStats)
    mood: PetMood = PetMood.HAPPY

    # 记录时间
    birthday: datetime = field(default_factory=datetime.now)
    last_interaction: Optional[datetime] = None
    last_fed: Optional[datetime] = None

    # 特殊标记
    is_legendary: bool = False  # 是否为传说级精灵
    owner_title: str = "见习铲屎官"

    # 临时状态
    is_sleeping: bool = False

    def get_display_emoji(self) -> str:
        """获取宠物的表情符号"""
        emoji_map = {
            PetType.PIXEL_FOX: {
                PetEvolution.EGG: "🥚",
                PetEvolution.BABY: "🦊",
                PetEvolution.JUVENILE: "🦊✨",
                PetEvolution.ADULT: "🌟🦊🌟",
                PetEvolution.MASTER: "🏆🦊🏆",
            },
            PetType.DATA_CAT: {
                PetEvolution.EGG: "🥚",
                PetEvolution.BABY: "🐱",
                PetEvolution.JUVENILE: "🐱✨",
                PetEvolution.ADULT: "🌟🐱🌟",
                PetEvolution.MASTER: "🏆🐱🏆",
            },
            PetType.ALGORITHM_DOG: {
                PetEvolution.EGG: "🥚",
                PetEvolution.BABY: "🐕",
                PetEvolution.JUVENILE: "🐕✨",
                PetEvolution.ADULT: "🌟🐕🌟",
                PetEvolution.MASTER: "🏆🐕🏆",
            },
            PetType.NEON_BIRD: {
                PetEvolution.EGG: "🥚",
                PetEvolution.BABY: "🐦",
                PetEvolution.JUVENILE: "🐦✨",
                PetEvolution.ADULT: "🌟🐦🌟",
                PetEvolution.MASTER: "🏆🐦🏆",
            },
            PetType.CRYSTAL_TURTLE: {
                PetEvolution.EGG: "🥚",
                PetEvolution.BABY: "🐢",
                PetEvolution.JUVENILE: "🐢✨",
                PetEvolution.ADULT: "🌟🐢🌟",
                PetEvolution.MASTER: "🏆🐢🏆",
            },
            PetType.STAR_BUNNY: {
                PetEvolution.EGG: "🥚",
                PetEvolution.BABY: "🐰",
                PetEvolution.JUVENILE: "🐰✨",
                PetEvolution.ADULT: "🌟🐰🌟",
                PetEvolution.MASTER: "🏆🐰🏆",
            },
        }
        return emoji_map.get(self.pet_type, {}).get(self.evolution, "🐾")

    def get_mood_emoji(self) -> str:
        """获取心情表情"""
        mood_emojis = {
            PetMood.HAPPY: "😊",
            PetMood.EXCITED: "🤩",
            PetMood.SLEEPY: "😴",
            PetMood.HUNGRY: "🍖",
            PetMood.CURIOUS: "🤔",
            PetMood.MYSTERIOUS: "🔮",
        }
        return mood_emojis.get(self.mood, "🐾")

    def get_title(self) -> str:
        """获取宠物称号"""
        if self.evolution == PetEvolution.EGG:
            return "神秘数据蛋"
        if self.evolution == PetEvolution.BABY:
            return f"初级{self._get_type_name()}"
        if self.evolution == PetEvolution.JUVENILE:
            return f"成长中的{self._get_type_name()}"
        if self.evolution == PetEvolution.ADULT:
            return f"首席数据{self._get_type_name()}"
        if self.evolution == PetEvolution.MASTER:
            return f"传说级{self._get_type_name()}大师"
        return self._get_type_name()

    def _get_type_name(self) -> str:
        names = {
            PetType.PIXEL_FOX: "数据狐",
            PetType.DATA_CAT: "分析猫",
            PetType.ALGORITHM_DOG: "算法狗",
            PetType.NEON_BIRD: "可视化鸟",
            PetType.CRYSTAL_TURTLE: "洞察龟",
            PetType.STAR_BUNNY: "统计兔",
        }
        return names.get(self.pet_type, "数据精灵")

    def add_experience(self, amount: int) -> bool:
        """增加经验值，返回是否升级"""
        self.stats.experience += amount
        leveled_up = False

        while self.stats.experience >= self.stats.max_experience:
            self.stats.experience -= self.stats.max_experience
            self.stats.level += 1
            self.stats.max_experience = int(self.stats.max_experience * 1.5)
            self.stats.intelligence += 2
            leveled_up = True

            # 升级时检查进化
            self._check_evolution()

        return leveled_up

    def _check_evolution(self):
        """检查进化条件"""
        if self.stats.level >= 3 and self.evolution == PetEvolution.EGG:
            self.evolution = PetEvolution.BABY
            return True
        if self.stats.level >= 8 and self.evolution == PetEvolution.BABY:
            self.evolution = PetEvolution.JUVENILE
            return True
        if self.stats.level >= 15 and self.evolution == PetEvolution.JUVENILE:
            self.evolution = PetEvolution.ADULT
            return True
        if self.stats.level >= 25 and self.stats.friendship >= 500 and self.evolution == PetEvolution.ADULT:
            self.evolution = PetEvolution.MASTER
            self.is_legendary = True
            return True
        return False

    def feed(self) -> Dict[str, Any]:
        """喂食"""
        self.stats.energy = min(100, self.stats.energy + 30)
        self.stats.happiness = min(100, self.stats.happiness + 10)
        self.stats.total_feeds += 1
        self.stats.friendship += 5
        self.last_fed = datetime.now()
        self.last_interaction = datetime.now()
        self.mood = PetMood.HAPPY

        leveled_up = self.add_experience(5)
        return {
            "success": True,
            "energy_gained": 30,
            "leveled_up": leveled_up,
            "message": f"{self.name} 吃得很开心！能量+30"
        }

    def pet(self) -> Dict[str, Any]:
        """抚摸"""
        self.stats.happiness = min(100, self.stats.happiness + 15)
        self.stats.friendship += 3
        self.last_interaction = datetime.now()

        # 抚摸有概率让宠物从好奇变成兴奋
        import random
        if random.random() > 0.7:
            self.mood = PetMood.EXCITED
            message = f"{self.name} 兴奋地蹭了蹭你！"
        else:
            self.mood = PetMood.HAPPY
            message = f"{self.name} 舒服地眯起了眼睛"

        return {
            "success": True,
            "happiness_gained": 15,
            "message": message
        }

    def play(self) -> Dict[str, Any]:
        """玩耍"""
        if self.stats.energy < 20:
            self.mood = PetMood.SLEEPY
            return {
                "success": False,
                "message": f"{self.name} 太累了，需要休息一下"
            }

        self.stats.energy -= 20
        self.stats.happiness = min(100, self.stats.happiness + 25)
        self.stats.friendship += 10
        self.stats.total_plays += 1
        self.last_interaction = datetime.now()
        self.mood = PetMood.EXCITED

        leveled_up = self.add_experience(10)
        return {
            "success": True,
            "energy_used": 20,
            "leveled_up": leveled_up,
            "message": f"和 {self.name} 玩得很开心！快乐值+25"
        }

    def on_analysis_complete(self, success: bool = True) -> Dict[str, Any]:
        """完成一次分析后的回调"""
        self.stats.total_analyses += 1
        result = {
            "exp_gained": 0,
            "leveled_up": False,
            "message": ""
        }

        if success:
            exp = 15 + (self.stats.intelligence // 5)
            leveled_up = self.add_experience(exp)
            self.stats.happiness = min(100, self.stats.happiness + 5)
            self.mood = PetMood.EXCITED

            result["exp_gained"] = exp
            result["leveled_up"] = leveled_up
            result["message"] = f"{self.name} 陪你完成了分析！经验+{exp}"

            # 小概率触发特殊事件
            import random
            if random.random() > 0.9:
                result["special_event"] = f"✨ {self.name} 发现了隐藏的数据洞察！"
        else:
            self.stats.energy = max(0, self.stats.energy - 10)
            self.mood = PetMood.CURIOUS
            result["message"] = f"{self.name} 歪着头看着你，似乎在想为什么..."

        self.last_interaction = datetime.now()
        return result

    def get_analysis_bonus(self) -> float:
        """获取分析加成系数"""
        base = 1.0
        base += self.stats.intelligence * 0.01  # 智力加成

        # 心情加成
        mood_bonus = {
            PetMood.HAPPY: 0.05,
            PetMood.EXCITED: 0.10,
            PetMood.CURIOUS: 0.03,
            PetMood.MYSTERIOUS: 0.15,  # 神秘状态有惊喜
            PetMood.SLEEPY: -0.05,
            PetMood.HUNGRY: -0.03,
        }
        base += mood_bonus.get(self.mood, 0)

        # 亲密度加成
        base += min(0.1, self.stats.friendship * 0.0002)

        return max(0.8, base)  # 最低 0.8 倍，最高无上限

    def to_dict(self) -> Dict[str, Any]:
        """序列化"""
        return {
            "user_id": self.user_id,
            "name": self.name,
            "pet_type": self.pet_type.value,
            "evolution": self.evolution.value,
            "mood": self.mood.value,
            "emoji": self.get_display_emoji(),
            "mood_emoji": self.get_mood_emoji(),
            "title": self.get_title(),
            "stats": {
                "level": self.stats.level,
                "experience": self.stats.experience,
                "max_experience": self.stats.max_experience,
                "happiness": self.stats.happiness,
                "energy": self.stats.energy,
                "intelligence": self.stats.intelligence,
                "friendship": self.stats.friendship,
                "total_analyses": self.stats.total_analyses,
            },
            "birthday": self.birthday.isoformat(),
            "is_legendary": self.is_legendary,
            "owner_title": self.owner_title,
            "is_sleeping": self.is_sleeping,
            "analysis_bonus": self.get_analysis_bonus(),
        }
