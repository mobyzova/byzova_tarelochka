from pymongo import MongoClient
from datetime import datetime
import bcrypt
from bson import ObjectId

class Database:
    def __init__(self, connection_string="mongodb://localhost:27017/"):
        try:
            self.client = MongoClient(connection_string)
            self.db = self.client["tarelochka_db"]
            self.users = self.db["users"]
            self.meals = self.db["meals"]
        except Exception as e:
            raise

    def create_user(self, username: str, email: str, password: str, profile: dict = None) -> dict:
        try:
            if self.users.find_one({"$or": [{"username": username}, {"email": email}]}):
                return {"success": False, "message": "Пользователь с таким именем или email уже существует"}

            salt = bcrypt.gensalt()
            password_hash = bcrypt.hashpw(password.encode('utf-8'), salt)

            default_profile = {
                "пол": "не указан",
                "возраст": 25,
                "рост": 170,
                "вес": 70,
                "уровень_активности": "умеренная",
                "цель": "поддержание",
                "целевой_вес": 70,
                "соотношение_бжу": {"углеводы": 40, "белки": 30, "жиры": 30},
                "ограничения": {"тип_питания": "стандартное", "медицинские_показания": []},
                "предпочтения": {"сложность_рецептов": "легкая", "доступность_ингредиентов": "обычные"}
            }

            if profile:
                default_profile.update(profile)

            user_doc = {
                "username": username,
                "email": email,
                "password_hash": password_hash,
                "profile": default_profile,
                "рассчитанные_метрики": self._calculate_metrics(default_profile),
                "created_at": datetime.now(),
                "updated_at": datetime.now()
            }

            result = self.users.insert_one(user_doc)

            return {
                "success": True,
                "message": "Пользователь успешно создан",
                "user_id": str(result.inserted_id)
            }

        except Exception as e:
            return {"success": False, "message": str(e)}

    def get_user_by_id(self, user_id: str) -> dict:
        try:
            user = self.users.find_one({"_id": ObjectId(user_id)})
            if user:
                user["_id"] = str(user["_id"])
                return user
            return None
        except Exception:
            return None

    def get_user_by_username(self, username: str) -> dict:
        user = self.users.find_one({"username": username})
        if user:
            user["_id"] = str(user["_id"])
            return user
        return None

    def authenticate_user(self, username: str, password: str) -> dict:
        user = self.get_user_by_username(username)
        if not user:
            return {"success": False, "message": "Пользователь не найден"}

        if bcrypt.checkpw(password.encode('utf-8'), user["password_hash"]):
            return {"success": True, "message": "Успешный вход", "user": user}
        else:
            return {"success": False, "message": "Неверный пароль"}

    def update_user_profile(self, user_id: str, profile_data: dict) -> dict:
        try:
            user = self.get_user_by_id(user_id)
            if not user:
                return {"success": False, "message": "Пользователь не найден"}

            current_profile = user.get("profile", {})
            current_profile.update(profile_data)

            new_metrics = self._calculate_metrics(current_profile)

            result = self.users.update_one(
                {"_id": ObjectId(user_id)},
                {
                    "$set": {
                        "profile": current_profile,
                        "рассчитанные_метрики": new_metrics,
                        "updated_at": datetime.now()
                    }
                }
            )

            if result.modified_count > 0:
                return {"success": True, "message": "Профиль обновлен", "metrics": new_metrics}
            return {"success": False, "message": "Изменений не было"}

        except Exception as e:
            return {"success": False, "message": str(e)}

    def _calculate_metrics(self, profile: dict) -> dict:
        personal = profile

        if personal.get("пол") == "мужской":
            bmr = 10 * personal.get("вес", 70) + 6.25 * personal.get("рост", 170) - 5 * personal.get("возраст", 25) + 5
        else:
            bmr = 10 * personal.get("вес", 70) + 6.25 * personal.get("рост", 170) - 5 * personal.get("возраст", 25) - 161

        activity_multipliers = {
            "сидячий": 1.2,
            "легкая": 1.375,
            "умеренная": 1.55,
            "высокая": 1.725,
            "очень высокая": 1.9
        }
        tdee = bmr * activity_multipliers.get(personal.get("уровень_активности", "умеренная"), 1.55)

        goal_adjustments = {
            "похудение": -500,
            "поддержание": 0,
            "набор массы": 300,
            "здоровое питание": -200
        }
        daily_calories = tdee + goal_adjustments.get(personal.get("цель", "поддержание"), 0)

        ratio = personal.get("соотношение_бжу", {"белки": 30, "углеводы": 40, "жиры": 30})
        daily_protein = (daily_calories * ratio.get("белки", 30) / 100) / 4
        daily_carbs = (daily_calories * ratio.get("углеводы", 40) / 100) / 4
        daily_fat = (daily_calories * ratio.get("жиры", 30) / 100) / 9

        return {
            "основной_обмен": round(bmr),
            "суточная_потребность": round(tdee),
            "дневные_калории": round(daily_calories),
            "дневные_белки": round(daily_protein),
            "дневные_углеводы": round(daily_carbs),
            "дневные_жиры": round(daily_fat)
        }

    def add_meal(self, user_id: str, meal_data: dict) -> dict:
        try:
            meal_doc = {
                "user_id": ObjectId(user_id),
                "name": meal_data.get("name"),
                "calories": meal_data.get("calories", 0),
                "protein": meal_data.get("protein", 0),
                "carbs": meal_data.get("carbs", 0),
                "fat": meal_data.get("fat", 0),
                "health_score": meal_data.get("health_score", 5),
                "confidence": meal_data.get("confidence", 0),
                "input_method": meal_data.get("input_method", "image"),
                "meal_time": datetime.now()
            }

            result = self.meals.insert_one(meal_doc)

            return {
                "success": True,
                "message": f"{meal_data.get('name')} добавлен в рацион",
                "meal_id": str(result.inserted_id)
            }

        except Exception as e:
            return {"success": False, "message": str(e)}

    def get_daily_stats(self, user_id: str) -> dict:
        today = datetime.now()
        start_of_day = datetime(today.year, today.month, today.day, 0, 0, 0)
        end_of_day = datetime(today.year, today.month, today.day, 23, 59, 59)

        try:
            meals = list(self.meals.find({
                "user_id": ObjectId(user_id),
                "meal_time": {"$gte": start_of_day, "$lte": end_of_day}
            }))

            user = self.get_user_by_id(user_id)
            metrics = user.get("рассчитанные_метрики", {}) if user else {}

            total_calories = sum(m.get("calories", 0) for m in meals)
            total_protein = sum(m.get("protein", 0) for m in meals)
            total_carbs = sum(m.get("carbs", 0) for m in meals)
            total_fat = sum(m.get("fat", 0) for m in meals)

            daily_goals = {
                "calories": metrics.get("дневные_калории", 2000),
                "protein": metrics.get("дневные_белки", 100),
                "carbs": metrics.get("дневные_углеводы", 250),
                "fat": metrics.get("дневные_жиры", 70)
            }

            for meal in meals:
                meal["_id"] = str(meal["_id"])
                meal["user_id"] = str(meal["user_id"])
                meal["meal_time"] = meal["meal_time"].strftime("%H:%M")

            return {
                "total_meals": len(meals),
                "total_calories": round(total_calories),
                "total_protein": round(total_protein),
                "total_carbs": round(total_carbs),
                "total_fat": round(total_fat),
                "meals": meals,
                "daily_goals": daily_goals,
                "progress": {
                    "calories_percent": min(100, int((total_calories / daily_goals["calories"]) * 100)) if daily_goals["calories"] > 0 else 0,
                    "protein_percent": min(100, int((total_protein / daily_goals["protein"]) * 100)) if daily_goals["protein"] > 0 else 0,
                    "carbs_percent": min(100, int((total_carbs / daily_goals["carbs"]) * 100)) if daily_goals["carbs"] > 0 else 0,
                    "fat_percent": min(100, int((total_fat / daily_goals["fat"]) * 100)) if daily_goals["fat"] > 0 else 0
                }
            }

        except Exception:
            return {
                "total_meals": 0,
                "total_calories": 0,
                "total_protein": 0,
                "total_carbs": 0,
                "total_fat": 0,
                "meals": [],
                "daily_goals": {},
                "progress": {}
            }

    def clear_user_meals(self, user_id: str) -> dict:
        today = datetime.now()
        start_of_day = datetime(today.year, today.month, today.day, 0, 0, 0)
        end_of_day = datetime(today.year, today.month, today.day, 23, 59, 59)

        try:
            result = self.meals.delete_many({
                "user_id": ObjectId(user_id),
                "meal_time": {"$gte": start_of_day, "$lte": end_of_day}
            })

            return {
                "success": True,
                "message": f"Удалено {result.deleted_count} записей",
                "deleted_count": result.deleted_count
            }

        except Exception as e:
            return {"success": False, "message": str(e)}