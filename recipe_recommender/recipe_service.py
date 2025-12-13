import os
import pickle
from typing import List, Dict, Any, Optional
import pandas as pd
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

class RecipeRecommendationService:
    def __init__(self, model_path='./models'):
        self.model_path = model_path
        self.recommender = None
        self.recipes = None
        self.ingredient_mlb = None
        self.loaded = False
        self.load_error = None

        self.load_models()

    def load_models(self):
        try:
            preprocessed_path = './preprocessed'
            model_path = self.model_path

            if not os.path.exists(preprocessed_path):
                self.load_error = f"Папка {preprocessed_path} не найдена"
                return

            recipes_file = os.path.join(preprocessed_path, 'recipes_processed.pkl')
            if not os.path.exists(recipes_file):
                self.load_error = f"Файл {recipes_file} не найден"
                return

            self.recipes = pd.read_pickle(recipes_file)

            required_columns = ['id', 'name', 'calories', 'cleaned_ingredients']
            missing_columns = [col for col in required_columns if col not in self.recipes.columns]
            if missing_columns:
                self.load_error = f"Отсутствуют колонки: {missing_columns}"
                return

            mlb_file = os.path.join(preprocessed_path, 'ingredient_mlb.pkl')
            if os.path.exists(mlb_file):
                with open(mlb_file, 'rb') as f:
                    self.ingredient_mlb = pickle.load(f)
            else:
                from collections import Counter
                all_ingredients = []
                for ingredients in self.recipes['cleaned_ingredients'].head(1000):
                    all_ingredients.extend(ingredients)

                ingredient_counts = Counter(all_ingredients)
                self.top_ingredients = [ing for ing, _ in ingredient_counts.most_common(1000)]

            model_file = os.path.join(model_path, 'recipe_recommender_model.h5')

            if not os.path.exists(model_file):
                self.simple_mode = True
            else:
                self.simple_mode = False
                try:
                    from recipe_recommender import RecipeRecommender

                    self.recommender = RecipeRecommender()

                    if 'ingredient_vector' in self.recipes.columns:
                        sample_vector = self.recipes['ingredient_vector'].iloc[0]
                        num_ingredients = len(sample_vector)
                        self.recommender.num_ingredients = num_ingredients

                    self.recommender.load_model(model_path)

                    self.recommender.recipes = self.recipes
                    self.recommender.ingredient_mlb = self.ingredient_mlb

                except Exception as e:
                    self.simple_mode = True

            self.loaded = True

        except Exception as e:
            self.load_error = str(e)
            self.loaded = False

    def get_available_ingredients(self, top_n=200) -> List[Dict]:
        if not self.loaded:
            return []

        try:
            if self.ingredient_mlb is not None:
                ingredients = self.ingredient_mlb.classes_
                return [{'name': ing, 'count': 1} for ing in ingredients[:top_n]]
            elif hasattr(self, 'top_ingredients'):
                return [{'name': ing, 'count': 1} for ing in self.top_ingredients[:top_n]]
            else:
                from collections import Counter
                all_ingredients = []

                sample_size = min(5000, len(self.recipes))
                for ingredients in self.recipes['cleaned_ingredients'].head(sample_size):
                    all_ingredients.extend(ingredients)

                ingredient_counts = Counter(all_ingredients)
                top_ingredients = ingredient_counts.most_common(top_n)

                return [{'name': name, 'count': count} for name, count in top_ingredients]

        except Exception as e:
            return []

    def get_recommendations_by_calories(self, target_calories: int,
                                        max_results: int = 10,
                                        dietary_preferences: Optional[Dict] = None) -> List[Dict]:
        if not self.loaded:
            return self._get_simple_calorie_recommendations(target_calories, max_results)

        try:
            if self.recommender and hasattr(self.recommender, 'recommend_by_calories'):
                recommendations = self.recommender.recommend_by_calories(
                    target_calories=target_calories,
                    max_results=max_results
                )
            else:
                recommendations = self._get_simple_calorie_recommendations(target_calories, max_results)

            if dietary_preferences:
                recommendations = self._filter_by_preferences(recommendations, dietary_preferences)

            return recommendations

        except Exception as e:
            return self._get_simple_calorie_recommendations(target_calories, max_results)

    def _get_simple_calorie_recommendations(self, target_calories: int,
                                            max_results: int = 10) -> List[Dict]:
        if self.recipes is None:
            return []

        try:
            self.recipes['calorie_diff'] = abs(self.recipes['calories'] - target_calories)

            sorted_recipes = self.recipes.sort_values('calorie_diff')

            top_recipes = sorted_recipes.head(max_results)

            recommendations = []
            for _, recipe in top_recipes.iterrows():
                rec = {
                    'id': recipe['id'],
                    'name': recipe['name'],
                    'calories': float(recipe['calories']),
                    'calorie_diff': float(recipe['calorie_diff']),
                    'ingredients': recipe['cleaned_ingredients']
                }

                if 'protein' in recipe:
                    rec['protein'] = float(recipe['protein'])
                if 'fat' in recipe:
                    rec['fat'] = float(recipe['fat'])
                if 'carbohydrates' in recipe:
                    rec['carbs'] = float(recipe['carbohydrates'])
                if 'minutes' in recipe:
                    rec['minutes'] = int(recipe['minutes'])

                recommendations.append(rec)

            return recommendations

        except Exception as e:
            return []

    def get_recommendations_by_ingredients(self, ingredients: List[str],
                                           max_results: int = 10,
                                           min_match_percentage: float = 10.0) -> List[Dict]:
        if not self.loaded:
            return self._get_simple_ingredient_recommendations(ingredients, max_results, min_match_percentage)

        try:
            if self.recommender and hasattr(self.recommender, 'recommend_by_ingredients'):
                recommendations = self.recommender.recommend_by_ingredients(
                    available_ingredients=ingredients,
                    max_results=max_results,
                    min_match=min_match_percentage / 100.0
                )
            else:
                recommendations = self._get_simple_ingredient_recommendations(ingredients, max_results,
                                                                              min_match_percentage)

            return recommendations

        except Exception as e:
            return self._get_simple_ingredient_recommendations(ingredients, max_results, min_match_percentage)

    def _get_simple_ingredient_recommendations(self, ingredients: List[str],
                                               max_results: int = 10,
                                               min_match_percentage: float = 10.0) -> List[Dict]:
        if self.recipes is None:
            return []

        try:
            recommendations = []
            ingredients_set = set(ing.lower() for ing in ingredients)

            for _, recipe in self.recipes.iterrows():
                recipe_ingredients = set(ing.lower() for ing in recipe['cleaned_ingredients'])

                if not recipe_ingredients:
                    continue

                overlap = len(recipe_ingredients.intersection(ingredients_set))
                total = len(recipe_ingredients)
                match_percentage = (overlap / max(total, 1)) * 100

                if match_percentage >= min_match_percentage:
                    rec = {
                        'id': recipe['id'],
                        'name': recipe['name'],
                        'calories': float(recipe['calories']),
                        'match_percentage': float(match_percentage),
                        'ingredient_overlap': overlap,
                        'total_ingredients': total,
                        'ingredients': list(recipe_ingredients)[:10],
                        'matching_ingredients': list(recipe_ingredients.intersection(ingredients_set))
                    }

                    if 'protein' in recipe:
                        rec['protein'] = float(recipe['protein'])
                    if 'fat' in recipe:
                        rec['fat'] = float(recipe['fat'])
                    if 'minutes' in recipe:
                        rec['minutes'] = int(recipe['minutes'])

                    recommendations.append(rec)

                if len(recommendations) >= max_results * 3:
                    break

            recommendations.sort(key=lambda x: x['match_percentage'], reverse=True)

            return recommendations[:max_results]

        except Exception as e:
            return []

    def get_hybrid_recommendations(self, target_calories: int,
                                   ingredients: List[str],
                                   max_results: int = 10,
                                   dietary_preferences: Optional[Dict] = None) -> List[Dict]:
        if not self.loaded:
            return self._get_simple_hybrid_recommendations(target_calories, ingredients, max_results)

        try:
            if self.recommender and hasattr(self.recommender, 'hybrid_recommendation'):
                recommendations = self.recommender.hybrid_recommendation(
                    target_calories=target_calories,
                    available_ingredients=ingredients,
                    max_results=max_results
                )
            else:
                recommendations = self._get_simple_hybrid_recommendations(target_calories, ingredients, max_results)

            if dietary_preferences:
                recommendations = self._filter_by_preferences(recommendations, dietary_preferences)

            return recommendations

        except Exception as e:
            return self._get_simple_hybrid_recommendations(target_calories, ingredients, max_results)

    def _get_simple_hybrid_recommendations(self, target_calories: int,
                                           ingredients: List[str],
                                           max_results: int = 10) -> List[Dict]:
        ingredient_recs = self._get_simple_ingredient_recommendations(ingredients, max_results * 3, 0)

        if not ingredient_recs:
            return self._get_simple_calorie_recommendations(target_calories, max_results)

        filtered_recs = []
        for rec in ingredient_recs:
            calorie_diff = abs(rec['calories'] - target_calories) / max(target_calories, 1)

            if calorie_diff <= 0.3:
                match_score = rec['match_percentage'] / 100 if 'match_percentage' in rec else 0.5
                calorie_score = 1 - calorie_diff
                combined_score = match_score * 0.7 + calorie_score * 0.3

                rec['combined_score'] = float(combined_score)
                rec['calorie_diff_percentage'] = float(calorie_diff * 100)
                filtered_recs.append(rec)

        if not filtered_recs:
            for rec in ingredient_recs[:max_results]:
                calorie_diff = abs(rec['calories'] - target_calories) / max(target_calories, 1)
                match_score = rec['match_percentage'] / 100 if 'match_percentage' in rec else 0.5
                combined_score = match_score * 0.8 + (1 - min(calorie_diff, 1)) * 0.2

                rec['combined_score'] = float(combined_score)
                rec['calorie_diff_percentage'] = float(calorie_diff * 100)
                filtered_recs.append(rec)

        filtered_recs.sort(key=lambda x: x.get('combined_score', 0), reverse=True)

        return filtered_recs[:max_results]

    def _filter_by_preferences(self, recommendations: List[Dict],
                               preferences: Dict) -> List[Dict]:
        filtered = []

        for recipe in recommendations:
            include = True

            diet_type = preferences.get('diet_type', '').lower()

            if diet_type == 'vegetarian' or diet_type == 'вегетарианское':
                meat_keywords = ['chicken', 'beef', 'pork', 'meat', 'fish', 'seafood',
                                 'bacon', 'sausage', 'ham', 'turkey', 'lamb']
                ingredients_text = ' '.join(recipe.get('ingredients', [])).lower()
                if any(keyword in ingredients_text for keyword in meat_keywords):
                    include = False

            elif diet_type == 'vegan' or diet_type == 'веганское':
                animal_keywords = ['chicken', 'beef', 'pork', 'meat', 'fish', 'seafood',
                                   'egg', 'milk', 'cheese', 'butter', 'yogurt', 'cream',
                                   'honey', 'gelatin']
                ingredients_text = ' '.join(recipe.get('ingredients', [])).lower()
                if any(keyword in ingredients_text for keyword in animal_keywords):
                    include = False

            max_time = preferences.get('max_prep_time')
            if max_time and recipe.get('minutes', 0) > max_time:
                include = False

            if include:
                filtered.append(recipe)

        return filtered

    def test_service(self):
        print(f"Статус загрузки: {'Загружен' if self.loaded else 'Не загружен'}")
        if self.load_error:
            print(f"Ошибка загрузки: {self.load_error}")

        if self.loaded:
            print(f"Количество рецептов: {len(self.recipes)}")
            print(f"Загружена модель: {'Да' if self.recommender else 'Нет'}")


if __name__ == "__main__":
    service = RecipeRecommendationService()
    service.test_service()