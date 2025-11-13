from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
import pandas as pd
import plotly.express as px
import plotly.io as pio
import os
import uuid
from datetime import datetime, timedelta
from werkzeug.utils import secure_filename
import json
import chardet
import threading
import time
from sqlalchemy import create_engine, text
import mysql.connector
import numpy as np
from plotly.subplots import make_subplots
import plotly.graph_objects as go

app = Flask(__name__)
app.secret_key = 'your_secret_key'
app.config['UPLOAD_FOLDER'] = 'data'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB limit

try:
    from database_config import DB_CONFIG
except ImportError:
    DB_CONFIG = {
        'host': 'localhost',
        'user': 'root',
        'password': 'efe123',
        'database': 'Sensor_DB'
    }

engine = None
try:
    engine = create_engine(f"mysql+mysqlconnector://{DB_CONFIG['user']}:{DB_CONFIG['password']}@{DB_CONFIG['host']}:3306/{DB_CONFIG['database']}")
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    print("âœ… Database connection successful!")
except Exception as e:
    print(f"âŒ Database connection failed: {e}")
    engine = None

CREDENTIALS_FILE = 'admin_credentials.json'
SECURITY_QUESTION = 'What is your favorite color?'
login_attempts = {"count": 0, "last_failed": None, "locked_until": None}

def load_credentials():
    if not os.path.exists(CREDENTIALS_FILE):
        creds = {'username': 'admin', 'password': 'password123', 'security_answer': 'blue'}
        with open(CREDENTIALS_FILE, 'w') as f:
            json.dump(creds, f)
        return creds
    with open(CREDENTIALS_FILE, 'r') as f:
        return json.load(f)

def save_credentials(creds):
    with open(CREDENTIALS_FILE, 'w') as f:
        json.dump(creds, f)

ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'xls'}
upload_progress_dict = {}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def detect_file_encoding(filepath):
    with open(filepath, 'rb') as file:
        raw_data = file.read()
        return chardet.detect(raw_data)['encoding']

def read_file_with_encoding(filepath, filename):
    encoding = detect_file_encoding(filepath)
    try:
        return pd.read_csv(filepath, encoding=encoding, nrows=4000)
    except Exception:
        return pd.read_csv(filepath, encoding='utf-8', errors='replace', nrows=4000)

def create_database_tables():
    if engine is None: return False
    try:
        with engine.connect() as conn:
            sql = """
            SELECT COUNT(*) FROM information_schema.tables 
            WHERE table_schema = 'Sensor_DB' AND table_name = 'EnvironmentalData'
            """
            return conn.execute(text(sql)).scalar() > 0
    except Exception as e:
        print(f"Error checking DB tables: {e}")
        return False

def insert_data_to_database(df, filename, location):
    if engine is None: return False, "No DB connection"
    if not create_database_tables(): return False, "EnvironmentalData table missing"
    try:
        records = []
        for _, row in df.iterrows():
            record = {}
            for col in df.columns:
                if col == 'ID': continue
                record[col] = None if pd.isna(row[col]) else (float(row[col]) if isinstance(row[col], (int, float)) else str(row[col]))
            records.append(record)

        with engine.connect() as conn:
            for record in records:
                cols = list(record.keys())
                placeholders = [f":{col}" for col in cols]
                sql = f"INSERT INTO EnvironmentalData ({', '.join(cols)}) VALUES ({', '.join(placeholders)})"
                conn.execute(text(sql), record)
            conn.commit()
        return True, f"{len(records)} records inserted"
    except Exception as e:
        return False, str(e)

def update_progress(upload_id, status, progress, message):
    upload_progress_dict[upload_id] = {
        'status': status,
        'progress': progress,
        'message': message,
        'timestamp': time.time()
    }

def cleanup_old_progress():
    now = time.time()
    upload_progress_dict.update({
        k: v for k, v in upload_progress_dict.items()
        if now - v.get('timestamp', 0) <= 3600
    })

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/dashboard')
def dashboard():
    if engine is None:
        return "Database not connected.", 500
    try:
        with engine.connect() as conn:
            df = pd.read_sql("SELECT * FROM EnvironmentalData", conn)

        if df.empty:
            return redirect(url_for('home'))

        # Clean up data
        metrics = ['Noise_Level', 'Carbon_Dioxide', 'pm25', 'pm10', 'Carbon_Monoxide', 'temperature']
        existing_metrics = [m for m in metrics if m in df.columns]
        if existing_metrics:
            df = df.dropna(subset=existing_metrics, how='all')

        # Location filtering
        selected_locations = request.args.getlist("locations")
        if selected_locations:
            df = df[df['Location'].isin(selected_locations)]
        all_locations = sorted(df['Location'].dropna().unique())

        # Handle timestamps
        timestamp_col = None
        if 'date_Australia_Sydney' in df.columns and df['date_Australia_Sydney'].notna().any():
            timestamp_col = 'date_Australia_Sydney'
        elif 'timestamp' in df.columns and df['timestamp'].notna().any():
            timestamp_col = 'timestamp'
        if timestamp_col:
            df['timestamp'] = pd.to_datetime(df[timestamp_col], errors='coerce')
        else:
            df['timestamp'] = pd.date_range(start='2024-01-01', periods=len(df), freq='H')

        df = df.dropna(subset=['timestamp'])
        df['date'] = df['timestamp'].dt.date
        df['day_of_week'] = df['timestamp'].dt.day_name()
        df['hour'] = df['timestamp'].dt.hour

        # Noise filtering
        if 'Noise_Level' in df.columns and df['Noise_Level'].notna().any():
            df = df[df['Noise_Level'].isna() | ((df['Noise_Level'] > 0) & (df['Noise_Level'] <= 150))]

        weekday_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

        # Colors
        location_colors = {
            'Ashley Street': '#1f77b4',
            'Duke St':       '#d62728',
            'Vine St':       '#2ca02c',
            'Unknown':       '#7f7f7f',
        }
        fallback_colors = ['#9467bd', '#8c564b', '#e377c2', '#17becf', '#bcbd22',
                           '#ff7f0e', '#1f77b4', '#2ca02c', '#d62728', '#7f7f7f']
        used = set(location_colors.values())
        color_iter = (c for c in fallback_colors if c not in used)
        for loc in all_locations:
            if loc not in location_colors:
                try:
                    location_colors[loc] = next(color_iter)
                except StopIteration:
                    location_colors[loc] = '#000000'

        # Aggregations
        agg_dict = {col: 'mean' for col in ['pm25', 'pm10', 'Noise_Level'] if col in df.columns}
        if agg_dict:
            grouped_day = df.groupby(['day_of_week', 'Location']).agg(agg_dict).reset_index()
            grouped_day['day_of_week'] = pd.Categorical(grouped_day['day_of_week'],
                                                        categories=weekday_order, ordered=True)
        else:
            grouped_day = pd.DataFrame(columns=['day_of_week', 'Location'])

        if existing_metrics:
            time_avg = df.groupby(['date', 'Location'])[existing_metrics].mean().reset_index()
        else:
            time_avg = pd.DataFrame(columns=['date', 'Location'])

        hourly_avg_pm25 = df.groupby('hour')['pm25'].mean().reset_index() if 'pm25' in df.columns else pd.DataFrame(columns=['hour','pm25'])
        hourly_avg_pm10 = df.groupby('hour')['pm10'].mean().reset_index() if 'pm10' in df.columns else pd.DataFrame(columns=['hour','pm10'])

        # PM2.5 charts (µg/m³)
        fig_pm25_time = px.line(time_avg, x="date", y="pm25", color="Location",
                                color_discrete_map=location_colors, title="PM2.5 Over Time (µg/m³)") \
            if not time_avg.empty and 'pm25' in time_avg.columns else px.line(title="PM2.5 Over Time - No Data Available")

        fig_pm25_day = px.bar(grouped_day.sort_values("day_of_week"), x="day_of_week", y="pm25",
                              color="Location", color_discrete_map=location_colors,
                              title="Average PM2.5 by Day (µg/m³)", barmode='group') \
            if not grouped_day.empty and 'pm25' in grouped_day.columns else px.bar(title="Average PM2.5 by Day - No Data Available")

        fig_hourly_pm25 = px.line(hourly_avg_pm25, x='hour', y='pm25', title='Average PM2.5 by Hour of Day (µg/m³)') \
            if not hourly_avg_pm25.empty else px.line(title='Average PM2.5 by Hour of Day - No Data')

        # PM10 charts (µg/m³)
        fig_pm10_time = px.line(time_avg, x="date", y="pm10", color="Location",
                                color_discrete_map=location_colors, title="PM10 Over Time (µg/m³)") \
            if not time_avg.empty and 'pm10' in time_avg.columns else px.line(title="PM10 Over Time - No Data Available")

        fig_pm10_day = px.bar(grouped_day.sort_values("day_of_week"), x="day_of_week", y="pm10",
                              color="Location", color_discrete_map=location_colors,
                              title="Average PM10 by Day (µg/m³)", barmode='group') \
            if not grouped_day.empty and 'pm10' in grouped_day.columns else px.bar(title="Average PM10 by Day - No Data Available")

        fig_hourly_pm10 = px.line(hourly_avg_pm10, x='hour', y='pm10', title='Average PM10 by Hour of Day (µg/m³)') \
            if not hourly_avg_pm10.empty else px.line(title='Average PM10 by Hour of Day - No Data')

        # Noise charts (dB)
        fig_noise_time = px.line(time_avg, x="date", y="Noise_Level", color="Location",
                                 color_discrete_map=location_colors, title="Noise Over Time (dB)") \
            if not time_avg.empty and 'Noise_Level' in time_avg.columns else px.line(title="Noise Over Time - No Data Available")

        fig_noise_day = px.bar(grouped_day.sort_values("day_of_week"), x="day_of_week", y="Noise_Level",
                               color="Location", color_discrete_map=location_colors,
                               title="Average Noise by Day (dB)", barmode='group') \
            if not grouped_day.empty and 'Noise_Level' in grouped_day.columns else px.bar(title="Average Noise by Day - No Data Available")

        # Dual axis: Temperature (°C) and CO2 (ppm)
        fig_dual_axis = make_subplots(specs=[[{"secondary_y": True}]])
        if not time_avg.empty:
            if 'temperature' in time_avg.columns:
                fig_dual_axis.add_trace(go.Scatter(x=time_avg['date'], y=time_avg['temperature'],
                                                   name="Temperature (°C)"), secondary_y=False)
            if 'Carbon_Dioxide' in time_avg.columns:
                fig_dual_axis.add_trace(go.Scatter(x=time_avg['date'], y=time_avg['Carbon_Dioxide'],
                                                   name="CO2 (ppm)"), secondary_y=True)
        fig_dual_axis.update_layout(title="Temperature (°C) and CO2 (ppm) Over Time")

        # Correlation heatmap
        numeric_df = df[existing_metrics].select_dtypes(include=['number']) if existing_metrics else pd.DataFrame()
        fig_corr = px.imshow(numeric_df.corr(), text_auto=True,
                             title="Correlation Heatmap", zmin=-1, zmax=1) \
            if not numeric_df.empty else px.imshow([[1]], title="Correlation Heatmap - No Numeric Data Available")

        # Noise vs Temperature (dB vs °C)
        fig_noise_vs_temp = px.scatter(df, x='temperature', y='Noise_Level',
                                       title="Noise (dB) vs Temperature (°C)", opacity=0.6, trendline="ols") \
            if 'temperature' in df.columns and 'Noise_Level' in df.columns and not df.empty \
            else px.scatter(title="Noise vs Temperature - No Data Available")

        # Exceedance chart with thresholds in title
        PM25_THRESHOLD = 25
        PM10_THRESHOLD = 50
        NOISE_THRESHOLD = 85
        if not df.empty:
            daily_max = df.groupby(['date', 'Location'])[['pm25', 'pm10', 'Noise_Level']].max().reset_index()
            exceedances = []
            for loc in daily_max['Location'].unique():
                subset = daily_max[daily_max['Location'] == loc]
                pm25_exceed = (subset['pm25'] > PM25_THRESHOLD).mean() * 100 if 'pm25' in subset else 0
                pm10_exceed = (subset['pm10'] > PM10_THRESHOLD).mean() * 100 if 'pm10' in subset else 0
                noise_exceed = (subset['Noise_Level'] > NOISE_THRESHOLD).mean() * 100 if 'Noise_Level' in subset else 0
                exceedances.extend([
                    {'Location': loc, 'Pollutant': 'PM2.5', 'Exceedance': float(pm25_exceed) if not np.isnan(pm25_exceed) else 0},
                    {'Location': loc, 'Pollutant': 'PM10',  'Exceedance': float(pm10_exceed) if not np.isnan(pm10_exceed) else 0},
                    {'Location': loc, 'Pollutant': 'Noise', 'Exceedance': float(noise_exceed) if not np.isnan(noise_exceed) else 0}
                ])
            exceed_df = pd.DataFrame(exceedances)
            exceed_df['Pollutant'] = pd.Categorical(exceed_df['Pollutant'], categories=['PM2.5','PM10','Noise'], ordered=True)
            fig_exceedance = px.bar(
                exceed_df, x="Pollutant", y="Exceedance",
                color="Location", barmode="group",
                color_discrete_map=location_colors,
                title="Days Exceeding Safe Limits (%)<br><sup>PM2.5: 25 µg/m³, PM10: 50 µg/m³, Noise: 85 dB</sup>",
                text=exceed_df["Exceedance"].round(1).astype(str) + "%"
            )
            fig_exceedance.update_traces(textposition="outside")
            fig_exceedance.update_layout(uniformtext_minsize=8, uniformtext_mode="hide")
        else:
            fig_exceedance = px.bar(title="Days Exceeding Safe Limits - No Data Available")

        return render_template(
            "dashboard.html",
            fig_pm25_time=fig_pm25_time.to_html(full_html=False),
            fig_pm25_day=fig_pm25_day.to_html(full_html=False),
            fig_hourly_pm25=fig_hourly_pm25.to_html(full_html=False),
            fig_pm10_time=fig_pm10_time.to_html(full_html=False),
            fig_pm10_day=fig_pm10_day.to_html(full_html=False),
            fig_hourly_pm10=fig_hourly_pm10.to_html(full_html=False),
            fig_noise_time=fig_noise_time.to_html(full_html=False),
            fig_noise_day=fig_noise_day.to_html(full_html=False),
            fig_dual_axis=pio.to_html(fig_dual_axis, full_html=False),
            fig_corr=fig_corr.to_html(full_html=False),
            fig_noise_vs_temp=fig_noise_vs_temp.to_html(full_html=False),
            fig_exceedance=fig_exceedance.to_html(full_html=False),
            all_locations=all_locations,
            selected_locations=selected_locations
        )

    except Exception as e:
        print(f"Dashboard error: {e}")
        import traceback; traceback.print_exc()
        return f"Error loading dashboard: {str(e)}", 500


@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('admin'): return redirect(url_for('upload'))
    error = None
    now = datetime.now()
    if login_attempts['locked_until'] and now < login_attempts['locked_until']:
        remaining = (login_attempts['locked_until'] - now).seconds
        error = f"Account locked. Try again in {remaining//60}m {remaining%60}s."
    elif request.method == 'POST':
        creds = load_credentials()
        if request.form['username'] == creds['username'] and request.form['password'] == creds['password']:
            session['admin'] = True
            login_attempts.update({"count": 0, "locked_until": None})
            return redirect(url_for('upload'))
        login_attempts['count'] += 1
        if login_attempts['count'] >= 3:
            login_attempts['locked_until'] = now + timedelta(minutes=5)
            error = "Too many failed attempts. Account locked for 5 minutes."
        else:
            error = f"Incorrect credentials. {3 - login_attempts['count']} attempt(s) left."
    return render_template("login.html", error=error)

@app.route('/logout')
def logout():
    session.pop('admin', None)
    return redirect(url_for('home'))

@app.route('/upload', methods=['GET', 'POST'])
def upload():
    if not session.get('admin'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        upload_id = request.form.get('upload_id', str(uuid.uuid4()))
        update_progress(upload_id, 'starting', 0, 'Starting upload...')
        try:
            if 'file' not in request.files:
                flash('No file selected', 'error')
                return render_template('upload.html')

            file = request.files['file']
            if file.filename == '' or not allowed_file(file.filename):
                flash('Invalid or empty file.', 'error')
                return render_template('upload.html')

            filename = secure_filename(file.filename)
            name, ext = os.path.splitext(filename)
            temp_filename = f"{name}_temp{ext}"
            temp_filepath = os.path.join(app.config['UPLOAD_FOLDER'], temp_filename)

            update_progress(upload_id, 'uploading', 50, 'Saving file...')
            file.save(temp_filepath)

            df = read_file_with_encoding(temp_filepath, filename)

            import re
            # Map common column name variations to our standard names
            column_map = {
                'noise|sound': 'Noise_Level',
                'co2|carbon dioxide': 'Carbon_Dioxide',
                'pm2.5|pm 2.5|pm_2_5|pm25': 'pm25',
                'pm10|pm 10|pm_10': 'pm10',
                'aqi|air quality index': 'Air_Quality_Index',
                'co|carbon monoxide': 'Carbon_Monoxide',
                'temperature|temp': 'temperature',
                'date (Australia/Sydney)|date_australia_sydney': 'date_Australia_Sydney'
            }

            columns_to_keep = []
            rename_dict = {}

            # Find matching columns using fuzzy matching
            for key, out_name in column_map.items():
                for variant in key.split('|'):
                    for col in df.columns:
                        col_norm = re.sub(r'[\s._]', '', col.strip().lower())
                        variant_norm = re.sub(r'[\s._]', '', variant.strip().lower())
                        if col_norm == variant_norm:
                            columns_to_keep.append(col)
                            rename_dict[col] = out_name
                            break
                    else:
                        continue
                    break

            # Keep any timestamp columns we find
            for col in ['timestamp', 'date (Australia/Sydney)']:
                if col in df.columns and col not in columns_to_keep:
                    columns_to_keep.append(col)
                    if col == 'date (Australia/Sydney)':
                        rename_dict[col] = 'date_Australia_Sydney'

            df = df[columns_to_keep].rename(columns=rename_dict)

            # Make sure we have a proper datetime column
            if 'date_Australia_Sydney' in df.columns:
                df['date_Australia_Sydney'] = pd.to_datetime(df['date_Australia_Sydney'], errors='coerce')
            elif 'timestamp' in df.columns:
                df['date_Australia_Sydney'] = pd.to_datetime(df['timestamp'], errors='coerce')

            df.dropna(subset=['date_Australia_Sydney'], inplace=True)

            # Remove rows where all sensor readings are missing
            metrics = ['Noise_Level', 'Carbon_Dioxide', 'pm25', 'Carbon_Monoxide', 'temperature']
            existing_metrics = [col for col in metrics if col in df.columns]
            if existing_metrics:
                df.dropna(subset=existing_metrics, how='all', inplace=True)

            # Remove extreme outliers using IQR method
            for col in df.select_dtypes(include=['number']).columns:
                if df[col].count() < 5:
                    continue
                Q1 = df[col].quantile(0.25)
                Q3 = df[col].quantile(0.75)
                IQR = Q3 - Q1
                filtered = df[(df[col] >= Q1 - 1.5 * IQR) & (df[col] <= Q3 + 1.5 * IQR)]
                if not filtered.empty:
                    df = filtered

            df.insert(0, 'ID', range(1, len(df) + 1))
            # Try to determine location from filename
            location = 'Ashley Street' if 'ashley' in filename.lower() else \
                       'Duke St' if 'duke' in filename.lower() else \
                       'Vine St' if 'vine' in filename.lower() else 'Unknown'
            df.insert(1, 'Location', location)

            update_progress(upload_id, 'uploading', 75, 'Saving to database...')
            success, message = insert_data_to_database(df, filename, location)
            if not success:
                os.remove(temp_filepath)
                update_progress(upload_id, 'error', 100, f'DB error: {message}')
                flash(f'Database error: {message}', 'error')
                return render_template('upload.html')

            os.remove(temp_filepath)
            update_progress(upload_id, 'completed', 100, 'Upload complete')
            flash('Upload successful.', 'success')
            return render_template('upload.html', filename=filename)

        except Exception as e:
            if os.path.exists(temp_filepath):
                os.remove(temp_filepath)
            update_progress(upload_id, 'error', 100, str(e))
            flash(f'Error: {str(e)}', 'error')
            return render_template('upload.html')

    return render_template('upload.html')

@app.route('/upload-progress/<upload_id>')
def get_upload_progress(upload_id):
    cleanup_old_progress()
    return jsonify(upload_progress_dict.get(upload_id, {'status': 'not_found', 'progress': 0, 'message': 'Upload not found'}))

@app.route('/api/upload', methods=['POST'])
def api_upload():
    if not session.get('admin'):
        return jsonify({'error': 'Unauthorized'}), 401
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type'}), 400

    filename = secure_filename(file.filename)
    name, ext = os.path.splitext(filename)
    unique_filename = f"{name}_{uuid.uuid4().hex[:8]}{ext}"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)

    try:
        file.save(filepath)
        df = read_file_with_encoding(filepath, filename)
        if df is None or df.empty:
            os.remove(filepath)
            return jsonify({'error': 'Could not read or empty file'}), 400
        stats = {
            'total_records': len(df),
            'valid_records': df.dropna().shape[0],
            'columns': df.columns.tolist()
        }
        fig = px.line(df, x=df.columns[0], y=df.columns[1], title=filename)
        return jsonify({
            'success': True,
            'message': 'Uploaded',
            'stats': stats,
            'graph_html': fig.to_html(full_html=False)
        })
    except Exception as e:
        if os.path.exists(filepath): os.remove(filepath)
        return jsonify({'error': str(e)}), 500

@app.route('/recover', methods=['GET', 'POST'])
def recover():
    error = None
    step = 1
    if request.method == 'POST':
        creds = load_credentials()
        username = request.form.get('username')
        answer = request.form.get('answer', '').strip().lower()
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        if request.form.get('step') == '2':
            if new_password != confirm_password:
                error = 'Passwords do not match.'
                step = 2
            elif not new_password:
                error = 'Password cannot be empty.'
                step = 2
            else:
                creds['password'] = new_password
                save_credentials(creds)
                flash('Password reset successful.', 'success')
                return redirect(url_for('login'))
        else:
            if username != creds['username']:
                error = 'Invalid username.'
            elif answer != creds['security_answer'].strip().lower():
                error = 'Incorrect security answer.'
            else:
                step = 2
        return render_template('recover.html', error=error, step=step, username=username, question=SECURITY_QUESTION)
    return render_template('recover.html', error=error, step=1, question=SECURITY_QUESTION)

@app.route('/change-password', methods=['GET', 'POST'])
def change_password():
    error = None
    if request.method == 'POST':
        creds = load_credentials()
        current_password = request.form.get('current_password')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')
        if current_password != creds['password']:
            error = 'Current password is incorrect.'
        elif new_password != confirm_password:
            error = 'New passwords do not match.'
        elif not new_password:
            error = 'New password cannot be empty.'
        else:
            creds['password'] = new_password
            save_credentials(creds)
            flash('Password changed successfully.', 'success')
            return redirect(url_for('home'))
    return render_template('change_password.html', error=error)

if __name__ == '__main__':
    app.run(debug=True, threaded=True)
