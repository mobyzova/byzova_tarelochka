import pandas as pd
import numpy as np
import os
import re
from sklearn.preprocessing import MultiLabelBinarizer, StandardScaler
import pickle


class RecipeDataLoader:
    def __init__(self, data_path='./recipe_data'):
        self.data_path = data_path
        self.recipes = None
        self.ingredient_mlb = None
        self.nutrition_scaler = None
        self.calorie_ranges = None
        self.top_ingredients = None
        self.ingredient_matrix = None

    def load_and_preprocess(self, recipes_file='RAW_recipes.csv',
                            interactions_file='RAW_interactions.csv'):

        file_path = os.path.join(self.data_path, recipes_file)
        recipes_df = pd.read_csv(file_path)

        if recipes_file == 'RAW_recipes.csv':
            recipes_df['ingredients'] = recipes_df['ingredients'].apply(
                lambda x: eval(x) if isinstance(x, str) else []
            )

            if 'steps' in recipes_df.columns:
                recipes_df['steps'] = recipes_df['steps'].apply(
                    lambda x: eval(x) if isinstance(x, str) else []
                )
            else:
                recipes_df['steps'] = [[] for _ in range(len(recipes_df))]

            if 'tags' in recipes_df.columns:
                recipes_df['tags'] = recipes_df['tags'].apply(
                    lambda x: eval(x) if isinstance(x, str) else []
                )
            else:
                recipes_df['tags'] = [[] for _ in range(len(recipes_df))]

            if 'nutrition' in recipes_df.columns:
                nutrition_data = recipes_df['nutrition'].apply(
                    lambda x: eval(x) if isinstance(x, str) else []
                )

                recipes_df['calories'] = nutrition_data.apply(lambda x: x[0] if len(x) > 0 else 0)
                recipes_df['fat'] = nutrition_data.apply(lambda x: x[1] if len(x) > 1 else 0)
                recipes_df['sugar'] = nutrition_data.apply(lambda x: x[2] if len(x) > 2 else 0)
                recipes_df['sodium'] = nutrition_data.apply(lambda x: x[3] if len(x) > 3 else 0)
                recipes_df['protein'] = nutrition_data.apply(lambda x: x[4] if len(x) > 4 else 0)
                recipes_df['saturated_fat'] = nutrition_data.apply(lambda x: x[5] if len(x) > 5 else 0)
                recipes_df['carbohydrates'] = nutrition_data.apply(lambda x: x[6] if len(x) > 6 else 0)

        elif recipes_file == 'PP_recipes.csv':
            if 'ingredient_ids' in recipes_df.columns:
                recipes_df['ingredient_ids'] = recipes_df['ingredient_ids'].apply(
                    lambda x: eval(x) if isinstance(x, str) else []
                )
                recipes_df['ingredients'] = [[] for _ in range(len(recipes_df))]

            if 'calorie_level' in recipes_df.columns:
                calorie_mapping = {0: 250, 1: 500, 2: 750, 3: 1000}
                recipes_df['calories'] = recipes_df['calorie_level'].map(calorie_mapping).fillna(500)

        else:
            return pd.DataFrame()

        if 'calories' in recipes_df.columns:
            recipes_df = recipes_df[recipes_df['calories'] > 0]
            recipes_df = recipes_df[recipes_df['calories'] < 5000]
        else:
            recipes_df['calories'] = 500

        if 'ingredients' not in recipes_df.columns or len(recipes_df['ingredients'].iloc[0]) == 0:
            recipes_df = recipes_df[recipes_df['ingredients'].apply(lambda x: len(x) > 0)]

        recipes_df['cleaned_ingredients'] = recipes_df['ingredients'].apply(
            self._normalize_ingredients
        )

        recipes_df = recipes_df[recipes_df['cleaned_ingredients'].apply(lambda x: len(x) > 0)]

        recipes_df['calorie_category'] = pd.cut(
            recipes_df['calories'],
            bins=[0, 200, 400, 600, 800, 1000, 1500, 2000, 5000],
            labels=['0-200', '200-400', '400-600', '600-800',
                    '800-1000', '1000-1500', '1500-2000', '2000+']
        )

        self._vectorize_ingredients(recipes_df)

        self._normalize_nutrition(recipes_df)

        self.recipes = recipes_df

        return recipes_df

    def _normalize_ingredients(self, ingredients):
        normalized = []
        ingredient_synonyms = {
            'veggies': 'vegetable',
            'veggie': 'vegetable',
            'vegetables': 'vegetable',
            'broth': 'stock',
            'sugar': 'white sugar',
            'oil': 'vegetable oil',
            'butter': 'unsalted butter',
            'salt': 'kosher salt',
            'pepper': 'black pepper',
            'flour': 'all purpose flour',
            'eggs': 'egg',
            'onions': 'onion',
            'garlics': 'garlic',
            'tomatoes': 'tomato',
            'carrots': 'carrot',
            'potatoes': 'potato',
            'chickens': 'chicken',
            'beefs': 'beef',
            'pork': 'pork',
            'cheeses': 'cheese',
            'milks': 'milk',
            'creams': 'cream',
            'yogurts': 'yogurt',
        }

        stop_words = {
            'chopped', 'diced', 'minced', 'sliced', 'fresh', 'dried',
            'ground', 'grated', 'crushed', 'optional', 'to taste',
            'divided', 'finely', 'coarsely', 'thick', 'thin', 'large',
            'small', 'medium', 'whole', 'halved', 'quartered', 'cubed',
            'shredded', 'beaten', 'softened', 'melted', 'cooled',
            'warmed', 'room temperature', 'cold', 'hot', 'warm',
            'packed', 'firmly', 'lightly', 'heavily', 'generously',
            'pinch', 'dash', 'sprinkle', 'handful', 'some', 'few'
        }

        for ing in ingredients:
            ing = str(ing).lower().strip()

            ing = re.split(r'[,;]', ing)[0].strip()

            ing = re.sub(r'\([^)]*\)', '', ing)

            ing = re.sub(
                r'\d+[/.]?\d*\s*(tsp|tbsp|cup|cups|oz|lb|g|kg|ml|l|tablespoon|teaspoon|'
                r'gram|kilogram|milliliter|liter|pound|ounce|inch|cm|mm|quart|pint|gallon)',
                '', ing)
            ing = re.sub(r'\d+[/.]?\d*\s*\w{0,2}', '', ing)

            ing = re.sub(r'[^\w\s]', ' ', ing)
            ing = re.sub(r'\s+', ' ', ing).strip()

            for old, new in ingredient_synonyms.items():
                if old in ing:
                    ing = ing.replace(old, new)

            words = [w for w in ing.split()
                     if w not in stop_words and len(w) > 2]

            if words:
                normalized_ing = ' '.join(words)
                if 'cream cheese' in normalized_ing:
                    normalized_ing = 'cream cheese'
                elif 'baking powder' in normalized_ing:
                    normalized_ing = 'baking powder'
                elif 'baking soda' in normalized_ing:
                    normalized_ing = 'baking soda'
                elif 'olive oil' in normalized_ing:
                    normalized_ing = 'olive oil'
                elif 'vegetable oil' in normalized_ing:
                    normalized_ing = 'vegetable oil'
                elif 'soy sauce' in normalized_ing:
                    normalized_ing = 'soy sauce'
                elif 'brown sugar' in normalized_ing:
                    normalized_ing = 'brown sugar'
                elif 'white sugar' in normalized_ing:
                    normalized_ing = 'white sugar'
                elif 'powdered sugar' in normalized_ing:
                    normalized_ing = 'powdered sugar'

                if normalized_ing and normalized_ing not in normalized:
                    normalized.append(normalized_ing)

        return normalized

    def _vectorize_ingredients(self, df):
        self.ingredient_mlb = MultiLabelBinarizer()
        ingredient_matrix = self.ingredient_mlb.fit_transform(df['cleaned_ingredients'])

        self.all_ingredients = self.ingredient_mlb.classes_
        self.ingredient_matrix = ingredient_matrix

        ingredient_sums = ingredient_matrix.sum(axis=0)
        top_indices = np.argsort(ingredient_sums)[-1000:]
        self.top_ingredients = self.ingredient_mlb.classes_[top_indices]

        df['ingredient_vector'] = list(ingredient_matrix[:, top_indices])

    def _normalize_nutrition(self, df):
        nutrition_features = ['calories', 'protein', 'fat', 'sodium', 'sugar']

        available_features = [f for f in nutrition_features if f in df.columns]

        if available_features:
            self.nutrition_scaler = StandardScaler()
            nutrition_data = df[available_features].fillna(0).values
            nutrition_normalized = self.nutrition_scaler.fit_transform(nutrition_data)

            for i, feature in enumerate(available_features):
                df[f'{feature}_normalized'] = nutrition_normalized[:, i]

    def get_ingredient_list(self, top_n=50):
        if self.ingredient_mlb is None:
            return []

        ingredient_counts = self.ingredient_matrix.sum(axis=0)
        sorted_indices = np.argsort(ingredient_counts)[::-1][:top_n]

        return [(self.all_ingredients[i], int(ingredient_counts[i]))
                for i in sorted_indices]

    def get_recipe_features(self, recipe_id):
        if self.recipes is None:
            raise ValueError("Данные не загружены. Вызовите load_and_preprocess() сначала.")

        recipe = self.recipes[self.recipes['id'] == recipe_id].iloc[0]

        features = {
            'id': recipe['id'],
            'name': recipe['name'],
            'ingredients': recipe['cleaned_ingredients'],
            'ingredient_vector': recipe['ingredient_vector'],
            'calories': recipe['calories'],
            'protein': recipe['protein'],
            'fat': recipe['fat'],
            'carbohydrates': recipe['carbohydrates'] if 'carbohydrates' in recipe else None,
            'minutes': recipe['minutes'],
            'tags': recipe['tags']
        }

        return features

    def save_preprocessed_data(self, path='./preprocessed'):
        os.makedirs(path, exist_ok=True)

        self.recipes.to_pickle(os.path.join(path, 'recipes_processed.pkl'))

        with open(os.path.join(path, 'ingredient_mlb.pkl'), 'wb') as f:
            pickle.dump(self.ingredient_mlb, f)

        with open(os.path.join(path, 'nutrition_scaler.pkl'), 'wb') as f:
            pickle.dump(self.nutrition_scaler, f)

    def load_preprocessed_data(self, path='./preprocessed'):
        if os.path.exists(os.path.join(path, 'recipes_processed.pkl')):
            self.recipes = pd.read_pickle(os.path.join(path, 'recipes_processed.pkl'))

            with open(os.path.join(path, 'ingredient_mlb.pkl'), 'rb') as f:
                self.ingredient_mlb = pickle.load(f)

            with open(os.path.join(path, 'nutrition_scaler.pkl'), 'rb') as f:
                self.nutrition_scaler = pickle.load(f)

            ingredient_matrix = self.ingredient_mlb.transform(self.recipes['cleaned_ingredients'])
            self.ingredient_matrix = ingredient_matrix
            self.all_ingredients = self.ingredient_mlb.classes_

            ingredient_sums = ingredient_matrix.sum(axis=0)
            top_indices = np.argsort(ingredient_sums)[-1000:]
            self.top_ingredients = self.ingredient_mlb.classes_[top_indices]

            return True
        return False