from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
from flask_cors import CORS
import os
import base64
from io import BytesIO
from PIL import Image
import tempfile
import numpy as np
from tensorflow.keras.preprocessing import image as keras_image
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
CORS(app)

from core.model_loader import ModelLoader
from services.ai_service import AIService
from recipe_recommender.recipe_service import RecipeRecommendationService
from database import Database

db = None
model_loader = None
ai_service = None
recipe_service = None


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Пожалуйста, войдите в систему', 'warning')
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function


def get_current_user():
    if 'user_id' not in session or db is None:
        return None
    return db.get_user_by_id(session['user_id'])


def init_db():
    global db
    try:
        db = Database("mongodb://localhost:27017/")
        db.client.admin.command('ping')
        print("MongoDB подключена успешно")
        return True
    except Exception as e:
        print(f"Ошибка подключения к MongoDB: {e}")
        db = None
        return False


def init_services():
    global model_loader, ai_service, recipe_service
    try:
        model_loader = ModelLoader()
        print("ModelLoader загружен")
    except Exception as e:
        print(f"ModelLoader: {e}")

    try:
        ai_service = AIService()
        print("AIService загружен")
    except Exception as e:
        print(f"AIService: {e}")

    try:
        recipe_service = RecipeRecommendationService()
        print("RecipeService загружен")
    except Exception as e:
        print(f"RecipeService: {e}")


db_connected = init_db()
init_services()


@app.route('/login')
def login_page():
    if 'user_id' in session:
        return redirect(url_for('index'))
    return render_template('login.html')


@app.route('/login', methods=['POST'])
def login():
    if db is None:
        flash('База данных недоступна. Попробуйте позже.', 'danger')
        return redirect(url_for('login_page'))

    username = request.form.get('username')
    password = request.form.get('password')

    if not username or not password:
        flash('Заполните все поля', 'warning')
        return redirect(url_for('login_page'))

    result = db.authenticate_user(username, password)

    if result['success']:
        session['user_id'] = result['user']['_id']
        session['username'] = result['user']['username']
        flash(f'Добро пожаловать, {username}!', 'success')
        return redirect(url_for('index'))
    else:
        flash(result['message'], 'danger')
        return redirect(url_for('login_page'))


@app.route('/register')
def register_page():
    if 'user_id' in session:
        return redirect(url_for('index'))
    return render_template('register.html')


@app.route('/register', methods=['POST'])
def register():
    if db is None:
        flash('База данных недоступна. Попробуйте позже.', 'danger')
        return redirect(url_for('register_page'))

    username = request.form.get('username')
    email = request.form.get('email')
    password = request.form.get('password')
    confirm_password = request.form.get('confirm_password')

    if not all([username, email, password, confirm_password]):
        flash('Заполните все поля', 'warning')
        return redirect(url_for('register_page'))

    if password != confirm_password:
        flash('Пароли не совпадают', 'warning')
        return redirect(url_for('register_page'))

    if len(password) < 6:
        flash('Пароль должен содержать минимум 6 символов', 'warning')
        return redirect(url_for('register_page'))

    result = db.create_user(username, email, password)

    if result['success']:
        flash(result['message'], 'success')
        return redirect(url_for('login_page'))
    else:
        flash(result['message'], 'danger')
        return redirect(url_for('register_page'))


@app.route('/logout')
def logout():
    session.clear()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('login_page'))


@app.route('/')
@login_required
def index():
    return render_template('index.html')


@app.route('/analyze')
@login_required
def analyze_page():
    return render_template('analyze.html')


@app.route('/diet')
@login_required
def diet_page():
    return render_template('diet.html')


@app.route('/ai')
@login_required
def ai_page():
    return render_template('ai_analysis.html')


@app.route('/recipes')
@login_required
def recipes_page():
    return render_template('recipes.html')


@app.route('/profile')
@login_required
def profile_page():
    user = get_current_user()
    return render_template('profile.html', user=user)


@app.route('/api/analyze', methods=['POST'])
def analyze_food():
    if model_loader is None or model_loader.model is None:
        return jsonify({'error': 'Модель не загружена'}), 503

    data = request.get_json()
    if not data or 'image' not in data:
        return jsonify({'error': 'Изображение не передано'}), 400

    try:
        image_data = base64.b64decode(data['image'])
        image = Image.open(BytesIO(image_data))

        if image.mode in ('P', 'RGBA', 'LA', 'PA'):
            if image.mode == 'RGBA':
                rgb_image = Image.new('RGB', image.size, (255, 255, 255))
                rgb_image.paste(image, mask=image.split()[3])
                image = rgb_image
            else:
                image = image.convert('RGB')

        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
            image.save(tmp.name, 'JPEG', quality=90)
            tmp_path = tmp.name

        img = keras_image.load_img(tmp_path, target_size=model_loader.target_size)
        img_array = keras_image.img_to_array(img)
        img_array = np.expand_dims(img_array, axis=0)
        img_array = model_loader.custom_preprocess(img_array)

        predictions = model_loader.model.predict(img_array, verbose=0)
        class_index = np.argmax(predictions)
        food_name = model_loader.class_names[class_index]
        confidence = float(predictions[0][class_index] * 100)

        food_info = model_loader.get_food_info(food_name, tmp_path)

        os.unlink(tmp_path)

        return jsonify({
            'food_name': food_name.replace('_', ' ').title(),
            'confidence': confidence,
            'calories': food_info.get('calories', 0),
            'protein': food_info.get('protein', 0),
            'carbs': food_info.get('carbs', 0),
            'fat': food_info.get('fat', 0),
            'health_score': food_info.get('health_score', 5)
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/add_meal', methods=['POST'])
@login_required
def add_meal():
    if db is None:
        return jsonify({'error': 'База данных недоступна'}), 503

    user_id = session['user_id']
    data = request.get_json()

    meal_data = {
        'name': data.get('name'),
        'calories': data.get('calories', 0),
        'protein': data.get('protein', 0),
        'carbs': data.get('carbs', 0),
        'fat': data.get('fat', 0),
        'health_score': data.get('health_score', 5),
        'confidence': data.get('confidence', 85),
        'input_method': 'web'
    }

    result = db.add_meal(user_id, meal_data)

    return jsonify({
        'success': result['success'],
        'message': result['message']
    })


@app.route('/api/diet_stats', methods=['GET'])
@login_required
def get_diet_stats():
    if db is None:
        return jsonify({'error': 'База данных недоступна'}), 503

    user_id = session['user_id']
    stats = db.get_daily_stats(user_id)
    return jsonify(stats)


@app.route('/api/clear_diet', methods=['POST'])
@login_required
def clear_diet():
    if db is None:
        return jsonify({'error': 'База данных недоступна'}), 503

    user_id = session['user_id']
    result = db.clear_user_meals(user_id)
    return jsonify(result)


@app.route('/api/ai_analysis', methods=['GET'])
@login_required
def ai_analysis():
    if db is None:
        return jsonify({'analysis': 'База данных недоступна'})

    if ai_service is None:
        return jsonify({'analysis': 'AI сервис не загружен'})

    user_id = session['user_id']
    stats = db.get_daily_stats(user_id)

    if stats['total_meals'] == 0:
        return jsonify({'analysis': 'Добавьте приемы пищи для анализа рациона'})

    user = get_current_user()
    profile = user.get('profile', {}) if user else {}

    prompt = f"""
ПРОФИЛЬ ПОЛЬЗОВАТЕЛЯ:
- Пол: {profile.get('пол', 'не указан')}
- Возраст: {profile.get('возраст', 25)} лет
- Рост: {profile.get('рост', 170)} см
- Вес: {profile.get('вес', 70)} кг
- Цель: {profile.get('цель', 'поддержание')}
- Уровень активности: {profile.get('уровень_активности', 'умеренная')}
- Тип питания: {profile.get('ограничения', {}).get('тип_питания', 'стандартное')}

ТЕКУЩИЙ РАЦИОН ЗА СЕГОДНЯ:
- Калории: {stats['total_calories']} из {stats['daily_goals'].get('calories', 2000)} ккал ({stats['progress'].get('calories_percent', 0)}%)
- Белки: {stats['total_protein']}г из {stats['daily_goals'].get('protein', 100)}г ({stats['progress'].get('protein_percent', 0)}%)
- Углеводы: {stats['total_carbs']}г из {stats['daily_goals'].get('carbs', 250)}г ({stats['progress'].get('carbs_percent', 0)}%)
- Жиры: {stats['total_fat']}г из {stats['daily_goals'].get('fat', 70)}г ({stats['progress'].get('fat_percent', 0)}%)

Проанализируй рацион и дай персонализированные рекомендации по улучшению питания.
"""

    analysis = ai_service.get_recommendations(prompt)
    return jsonify({'analysis': analysis})


@app.route('/api/recipes', methods=['POST'])
def get_recipes():
    data = request.get_json()
    target_calories = data.get('target_calories', 500)
    ingredients = data.get('ingredients', [])

    if recipe_service is None:
        return jsonify({'error': 'Сервис рецептов не загружен'}), 503

    if ingredients:
        recommendations = recipe_service.get_hybrid_recommendations(
            target_calories=target_calories,
            ingredients=ingredients,
            max_results=10
        )
    else:
        recommendations = recipe_service.get_recommendations_by_calories(
            target_calories=target_calories,
            max_results=10
        )

    return jsonify({'recipes': recommendations})


@app.route('/api/user_profile', methods=['GET'])
@login_required
def get_user_profile():
    if db is None:
        return jsonify({'error': 'База данных недоступна'}), 503

    user = get_current_user()
    if user:
        return jsonify({
            'personal': user.get('profile', {}),
            'ограничения': user.get('profile', {}).get('ограничения', {}),
            'предпочтения': user.get('profile', {}).get('предпочтения', {}),
            'рассчитанные_метрики': user.get('рассчитанные_метрики', {})
        })
    return jsonify({'error': 'Пользователь не найден'}), 404


@app.route('/api/user_profile', methods=['POST'])
@login_required
def update_user_profile():
    if db is None:
        return jsonify({'error': 'База данных недоступна'}), 503

    user_id = session['user_id']
    data = request.get_json()

    profile_updates = {}

    if 'personal' in data:
        profile_updates.update(data['personal'])
    if 'restrictions' in data:
        profile_updates['ограничения'] = data['restrictions']
    if 'preferences' in data:
        profile_updates['предпочтения'] = data['preferences']

    result = db.update_user_profile(user_id, profile_updates)

    if result['success']:
        return jsonify({
            'success': True,
            'message': result['message'],
            'profile': profile_updates,
            'рассчитанные_метрики': result.get('metrics', {})
        })
    else:
        return jsonify({'error': result['message']}), 400


if __name__ == '__main__':
    print("http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)