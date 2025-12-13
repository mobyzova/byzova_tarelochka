import tensorflow as tf
from tensorflow.keras import layers, models, Model
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau
import numpy as np
from sklearn.neighbors import NearestNeighbors
from sklearn.metrics import precision_score, recall_score, f1_score
import joblib
import os
import sys
import re


sys.path.append(os.path.dirname(os.path.abspath(__file__)))


class RecipeRecommender:
    def __init__(self, embedding_dim=128, num_ingredients=1000):
        self.embedding_dim = embedding_dim
        self.num_ingredients = num_ingredients
        self.model = None
        self.ingredient_encoder = None
        self.knn_model = None
        self.recipes = None
        self.ingredient_mlb = None

    def build_hybrid_model(self):
        ingredient_input = layers.Input(shape=(self.num_ingredients,), name='ingredient_input')
        nutrition_input = layers.Input(shape=(6,), name='nutrition_input')

        ingredient_dense = layers.Dense(512, activation='relu')(ingredient_input)
        ingredient_dense = layers.BatchNormalization()(ingredient_dense)
        ingredient_dense = layers.Dropout(0.3)(ingredient_dense)
        ingredient_dense = layers.Dense(256, activation='relu')(ingredient_dense)

        nutrition_dense = layers.Dense(64, activation='relu')(nutrition_input)
        nutrition_dense = layers.Dropout(0.2)(nutrition_dense)
        nutrition_dense = layers.Dense(32, activation='relu')(nutrition_dense)

        concatenated = layers.Concatenate()([ingredient_dense, nutrition_dense])

        encoded = layers.Dense(256, activation='relu')(concatenated)
        encoded = layers.Dropout(0.3)(encoded)
        encoded = layers.Dense(self.embedding_dim, activation='relu', name='recipe_embedding')(encoded)

        ingredient_output = layers.Dense(self.num_ingredients, activation='sigmoid', name='ingredient_output')(encoded)

        self.model = Model(
            inputs=[ingredient_input, nutrition_input],
            outputs=ingredient_output
        )

        self.model.compile(
            optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
            loss='binary_crossentropy',
            metrics=[
                tf.keras.metrics.Precision(name='precision'),
                tf.keras.metrics.Recall(name='recall'),
                tf.keras.metrics.AUC(name='auc', curve='PR'),
                tf.keras.metrics.BinaryAccuracy(name='binary_accuracy')
            ]
        )

        return self.model

    def prepare_training_data(self, recipes_df):
        X_ingredients = np.array(recipes_df['ingredient_vector'].tolist())

        nutrition_features = ['calories', 'protein', 'fat', 'sodium', 'sugar', 'minutes']

        X_nutrition = np.zeros((len(recipes_df), 6))

        for i, feature in enumerate(nutrition_features):
            if feature in recipes_df.columns:
                values = recipes_df[feature].fillna(0).values
                if feature in ['calories', 'minutes']:
                    values = np.log1p(values)

                values = (values - values.mean()) / (values.std() + 1e-8)
                X_nutrition[:, i] = values

        y = X_ingredients

        return (X_ingredients, X_nutrition), y

    def _calculate_sample_weights(self, X_ingredients):
        ingredient_counts = X_ingredients.sum(axis=0)
        total_samples = len(X_ingredients)

        ingredient_freq = ingredient_counts / total_samples

        sample_weights = np.ones(len(X_ingredients))

        for i in range(len(X_ingredients)):
            rare_ingredients = 0
            for j in range(len(X_ingredients[i])):
                if X_ingredients[i][j] > 0 and ingredient_freq[j] < 0.001:
                    rare_ingredients += 1

            if rare_ingredients > 0:
                sample_weights[i] = 1.0 + (rare_ingredients * 0.1)

        return sample_weights

    def train(self, recipes_df, epochs=30, batch_size=128, validation_split=0.2):
        (X_ingredients, X_nutrition), y = self.prepare_training_data(recipes_df)

        if self.model is None:
            self.build_hybrid_model()

        sample_weights = self._calculate_sample_weights(X_ingredients)

        callbacks = [
            EarlyStopping(
                monitor='val_auc',
                patience=8,
                restore_best_weights=True,
                min_delta=0.001
            ),
            ReduceLROnPlateau(
                monitor='val_loss',
                factor=0.5,
                patience=5,
                min_lr=1e-6
            )
        ]

        history = self.model.fit(
            [X_ingredients, X_nutrition],
            y,
            epochs=epochs,
            batch_size=batch_size,
            validation_split=validation_split,
            callbacks=callbacks,
            sample_weight=sample_weights,
            verbose=1
        )

        self._create_encoder_model()

        self._train_knn_model(X_ingredients, X_nutrition)

        return history

    def evaluate_model(self, recipes_df):
        (X_ingredients, X_nutrition), y = self.prepare_training_data(recipes_df)

        y_pred = self.model.predict([X_ingredients, X_nutrition], verbose=0)
        y_pred_binary = (y_pred > 0.5).astype(int)

        precision_scores = []
        recall_scores = []
        f1_scores = []

        ingredient_counts = y.sum(axis=0)
        top_indices = np.argsort(ingredient_counts)[-100:]

        for idx in top_indices:
            if y[:, idx].sum() > 10:
                precision = precision_score(y[:, idx], y_pred_binary[:, idx], zero_division=0)
                recall = recall_score(y[:, idx], y_pred_binary[:, idx], zero_division=0)

                precision_scores.append(precision)
                recall_scores.append(recall)

                if precision + recall > 0:
                    f1 = 2 * precision * recall / (precision + recall)
                    f1_scores.append(f1)

        print(f"Precision: {np.mean(precision_scores):.4f}")
        print(f"Recall: {np.mean(recall_scores):.4f}")
        print(f"F1-score: {np.mean(f1_scores):.4f}")

        y_flat = y.flatten()
        y_pred_flat = y_pred_binary.flatten()

        micro_precision = precision_score(y_flat, y_pred_flat, zero_division=0)
        micro_recall = recall_score(y_flat, y_pred_flat, zero_division=0)
        micro_f1 = f1_score(y_flat, y_pred_flat, zero_division=0)

        print(f"Micro Precision: {micro_precision:.4f}")
        print(f"Micro Recall: {micro_recall:.4f}")
        print(f"Micro F1-score: {micro_f1:.4f}")

    def _create_encoder_model(self):
        if self.model is None:
            raise ValueError("Модель не обучена")

        self.ingredient_encoder = Model(
            inputs=self.model.input,
            outputs=self.model.get_layer('recipe_embedding').output
        )

    def _train_knn_model(self, X_ingredients, X_nutrition):
        embeddings = self.ingredient_encoder.predict([X_ingredients, X_nutrition], verbose=0)

        self.knn_model = NearestNeighbors(n_neighbors=100, metric='cosine', algorithm='brute')
        self.knn_model.fit(embeddings)

    def get_embeddings(self, ingredient_vector, nutrition_vector):
        if self.ingredient_encoder is None:
            raise ValueError("Энкодер не инициализирован. Сначала обучите модель.")

        ingredient_input = np.array([ingredient_vector])
        nutrition_input = np.array([nutrition_vector])

        embedding = self.ingredient_encoder.predict([ingredient_input, nutrition_input], verbose=0)

        return embedding[0]

    def recommend_by_calories(self, target_calories, max_results=10, tolerance=100):
        if self.recipes is None:
            raise ValueError("Данные не загружены")

        mask = (self.recipes['calories'] >= target_calories - tolerance) & \
               (self.recipes['calories'] <= target_calories + tolerance)

        filtered_recipes = self.recipes[mask]

        if len(filtered_recipes) == 0:
            tolerance *= 2
            mask = (self.recipes['calories'] >= target_calories - tolerance) & \
                   (self.recipes['calories'] <= target_calories + tolerance)
            filtered_recipes = self.recipes[mask]

        if len(filtered_recipes) == 0:
            self.recipes['calorie_diff'] = abs(self.recipes['calories'] - target_calories)
            filtered_recipes = self.recipes.nsmallest(max_results * 2, 'calorie_diff')

        filtered_recipes = filtered_recipes.copy()
        filtered_recipes['calorie_diff'] = abs(filtered_recipes['calories'] - target_calories)
        filtered_recipes = filtered_recipes.sort_values('calorie_diff')

        recommendations = filtered_recipes.head(max_results)

        return [
            {
                'id': row['id'],
                'name': row['name'],
                'calories': float(row['calories']),
                'protein': float(row['protein']) if 'protein' in row else 0,
                'fat': float(row['fat']) if 'fat' in row else 0,
                'carbs': float(row['carbohydrates']) if 'carbohydrates' in row else 0,
                'ingredients': row['cleaned_ingredients'],
                'minutes': int(row['minutes']) if 'minutes' in row else 0,
                'calorie_diff': float(row['calorie_diff'])
            }
            for _, row in recommendations.iterrows()
        ]

    def _normalize_ingredients_simple(self, ingredients):
        normalized = []
        ingredient_synonyms = {
            'butter': 'unsalted butter',
            'salt': 'kosher salt',
            'pepper': 'black pepper',
            'flour': 'all purpose flour',
            'eggs': 'egg',
            'onions': 'onion',
            'garlics': 'garlic',
            'tomatoes': 'tomato',
            'chickens': 'chicken',
            'sugar': 'white sugar',
            'oil': 'vegetable oil',
            'cheeses': 'cheese',
            'milks': 'milk',
        }

        for ing in ingredients:
            ing = str(ing).lower().strip()

            ing = re.split(r'[,;]', ing)[0].strip()
            ing = re.sub(r'\d+[/.]?\d*\s*\w*', '', ing)
            ing = re.sub(r'[^\w\s]', ' ', ing)
            ing = re.sub(r'\s+', ' ', ing).strip()

            for old, new in ingredient_synonyms.items():
                if old in ing:
                    ing = ing.replace(old, new)

            if ing and len(ing) > 2:
                if 'olive oil' in ing:
                    ing = 'olive oil'
                elif 'cream cheese' in ing:
                    ing = 'cream cheese'
                elif 'baking powder' in ing:
                    ing = 'baking powder'
                elif 'brown sugar' in ing:
                    ing = 'brown sugar'

                normalized.append(ing)

        return normalized

    def recommend_by_ingredients(self, available_ingredients, max_results=10, min_match=0.1):
        if self.recipes is None or self.ingredient_mlb is None:
            raise ValueError("Данные или модель не загружены")

        cleaned_ingredients = self._normalize_ingredients_simple(available_ingredients)

        if not cleaned_ingredients:
            return []

        try:
            all_ingredient_vector = self.ingredient_mlb.transform([cleaned_ingredients])

            if all_ingredient_vector.shape[1] > self.num_ingredients:
                ingredient_vector = all_ingredient_vector[:, :self.num_ingredients]
            else:
                ingredient_vector = np.zeros((1, self.num_ingredients))
                ingredient_vector[0, :all_ingredient_vector.shape[1]] = all_ingredient_vector[0]
        except ValueError as e:
            return self._recommend_by_ingredients_simple(cleaned_ingredients, max_results)

        nutrition_vector = np.zeros((1, 6))

        query_embedding = self.get_embeddings(ingredient_vector[0], nutrition_vector[0])

        if self.knn_model is not None:
            distances, indices = self.knn_model.kneighbors([query_embedding], n_neighbors=max_results * 3)
            indices = indices[0]
        else:
            indices = list(range(min(len(self.recipes), max_results * 10)))

        recommendations = []
        for idx in indices:
            if idx >= len(self.recipes):
                continue

            recipe = self.recipes.iloc[idx]
            recipe_ingredients = set(recipe['cleaned_ingredients'])
            query_set = set(cleaned_ingredients)

            if not recipe_ingredients:
                continue

            overlap = len(recipe_ingredients.intersection(query_set))
            match_percentage = (overlap / max(len(recipe_ingredients), 1)) * 100

            if match_percentage >= min_match * 100:
                missing_ingredients = list(recipe_ingredients - query_set)[:5]

                recommendations.append({
                    'id': recipe['id'],
                    'name': recipe['name'],
                    'calories': float(recipe['calories']) if 'calories' in recipe else 0,
                    'protein': float(recipe['protein']) if 'protein' in recipe else 0,
                    'fat': float(recipe['fat']) if 'fat' in recipe else 0,
                    'match_percentage': float(match_percentage),
                    'ingredient_overlap': int(overlap),
                    'total_ingredients': len(recipe_ingredients),
                    'matching_ingredients': list(recipe_ingredients.intersection(query_set)),
                    'missing_ingredients': missing_ingredients,
                    'minutes': int(recipe['minutes']) if 'minutes' in recipe else 0
                })

        recommendations.sort(key=lambda x: x['match_percentage'], reverse=True)

        return recommendations[:max_results]

    def _recommend_by_ingredients_simple(self, ingredients, max_results=10):
        recommendations = []

        for _, recipe in self.recipes.iterrows():
            recipe_ingredients = set(recipe['cleaned_ingredients'])
            query_set = set(ingredients)

            if not recipe_ingredients or not query_set:
                continue

            intersection = len(recipe_ingredients.intersection(query_set))
            union = len(recipe_ingredients.union(query_set))

            if union > 0:
                similarity = intersection / union

                if similarity > 0.1:
                    recommendations.append({
                        'id': recipe['id'],
                        'name': recipe['name'],
                        'calories': float(recipe['calories']),
                        'similarity': float(similarity),
                        'match_percentage': float(similarity * 100),
                        'matching_ingredients': list(recipe_ingredients.intersection(query_set)),
                        'total_ingredients': len(recipe_ingredients),
                        'missing_ingredients': list(recipe_ingredients - query_set)[:5],
                        'minutes': int(recipe['minutes'])
                    })

        recommendations.sort(key=lambda x: x['similarity'], reverse=True)
        return recommendations[:max_results]

    def hybrid_recommendation(self, target_calories, available_ingredients, max_results=10):
        ingredient_recs = self.recommend_by_ingredients(available_ingredients, max_results * 3)

        if not ingredient_recs:
            calorie_recs = self.recommend_by_calories(target_calories, max_results)
            for rec in calorie_recs:
                if 'match_percentage' not in rec:
                    rec['match_percentage'] = 0
                if 'ingredient_overlap' not in rec:
                    rec['ingredient_overlap'] = 0
                if 'total_ingredients' not in rec:
                    rec['total_ingredients'] = len(rec.get('ingredients', []))
            return calorie_recs

        filtered_recs = []
        for rec in ingredient_recs:
            calorie_diff = abs(rec['calories'] - target_calories) / max(target_calories, 1)

            if calorie_diff <= 0.3:
                match_score = rec['match_percentage'] / 100
                calorie_score = 1 - calorie_diff
                combined_score = match_score * 0.7 + calorie_score * 0.3

                rec['combined_score'] = float(combined_score)
                rec['calorie_diff_percentage'] = float(calorie_diff * 100)
                if 'ingredients' not in rec or not rec['ingredients']:
                    rec['ingredients'] = rec.get('matching_ingredients', []) + rec.get('missing_ingredients', [])
                filtered_recs.append(rec)

        if not filtered_recs:
            for rec in ingredient_recs[:max_results]:
                calorie_diff = abs(rec['calories'] - target_calories) / max(target_calories, 1)
                match_score = rec['match_percentage'] / 100
                combined_score = match_score * 0.8 + (1 - min(calorie_diff, 1)) * 0.2

                rec['combined_score'] = float(combined_score)
                rec['calorie_diff_percentage'] = float(calorie_diff * 100)
                if 'ingredients' not in rec or not rec['ingredients']:
                    rec['ingredients'] = rec.get('matching_ingredients', []) + rec.get('missing_ingredients', [])
                filtered_recs.append(rec)

        filtered_recs.sort(key=lambda x: x['combined_score'], reverse=True)

        return filtered_recs[:max_results]

    def save_model(self, path='./models'):
        os.makedirs(path, exist_ok=True)

        self.model.save(os.path.join(path, 'recipe_recommender_model.h5'))

        if self.ingredient_encoder:
            self.ingredient_encoder.save(os.path.join(path, 'recipe_encoder_model.h5'))

        if self.knn_model:
            joblib.dump(self.knn_model, os.path.join(path, 'knn_model.joblib'))

    def load_model(self, path='./models'):
        try:
            if os.path.exists(os.path.join(path, 'recipe_recommender_model.h5')):
                self.model = tf.keras.models.load_model(os.path.join(path, 'recipe_recommender_model.h5'))

            if os.path.exists(os.path.join(path, 'recipe_encoder_model.h5')):
                self.ingredient_encoder = tf.keras.models.load_model(os.path.join(path, 'recipe_encoder_model.h5'))

            if os.path.exists(os.path.join(path, 'knn_model.joblib')):
                self.knn_model = joblib.load(os.path.join(path, 'knn_model.joblib'))

        except Exception as e:
            print(f"Ошибка при загрузке моделей: {e}")