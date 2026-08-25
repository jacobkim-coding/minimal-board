import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from supabase import create_client, Client
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
template_dir = os.path.join(base_dir, 'templates')
static_dir = os.path.join(base_dir, 'static')

app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'default-dev-secret-key-12345')

url: str = os.environ.get("SUPABASE_URL", "")
key: str = os.environ.get("SUPABASE_KEY", "")

supabase: Client = None
if url and key:
    supabase = create_client(url, key)

@app.context_processor
def inject_user():
    user = None
    if 'user_id' in session:
        user = {
            'id': session['user_id'],
            'email': session['user_email'],
            'name': session['user_name']
        }
    return dict(current_user=user)

@app.route('/')
def index():
    if not supabase:
        flash("데이터베이스가 연결되지 않았습니다. 환경 변수를 확인해주세요.")
        return render_template('index.html', posts=[])
    
    try:
        response = supabase.table('posts').select('*, users(name)').order('created_at', desc=True).execute()
        posts = response.data
        return render_template('index.html', posts=posts)
    except Exception as e:
        print(f"Error fetching posts: {e}")
        return render_template('index.html', posts=[])

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        name = request.form.get('name')

        if not supabase:
            flash("DB 연결 오류")
            return redirect(url_for('signup'))
        
        existing = supabase.table('users').select('id').eq('email', email).execute()
        if existing.data:
            flash("이미 존재하는 이메일입니다.")
            return redirect(url_for('signup'))
        
        hashed_pw = generate_password_hash(password)
        try:
            supabase.table('users').insert({
                'email': email,
                'password_hash': hashed_pw,
                'name': name
            }).execute()
            flash("회원가입이 완료되었습니다. 로그인해주세요.")
            return redirect(url_for('login'))
        except Exception as e:
            flash(f"오류가 발생했습니다: {str(e)}")
            return redirect(url_for('signup'))

    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        if not supabase:
            flash("DB 연결 오류")
            return redirect(url_for('login'))

        response = supabase.table('users').select('*').eq('email', email).execute()
        user_data = response.data

        if user_data and check_password_hash(user_data[0]['password_hash'], password):
            session['user_id'] = user_data[0]['id']
            session['user_email'] = user_data[0]['email']
            session['user_name'] = user_data[0]['name']
            return redirect(url_for('index'))
        else:
            flash("이메일 또는 비밀번호가 올바르지 않습니다.")
            return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/post/create', methods=['GET', 'POST'])
def create_post():
    if 'user_id' not in session:
        flash("로그인이 필요합니다.")
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        
        try:
            supabase.table('posts').insert({
                'title': title,
                'content': content,
                'user_id': session['user_id']
            }).execute()
            return redirect(url_for('index'))
        except Exception as e:
            flash("게시글 작성 중 오류가 발생했습니다.")
            return redirect(url_for('create_post'))
            
    return render_template('create_post.html')

@app.route('/post/<int:post_id>', methods=['GET'])
def view_post(post_id):
    if not supabase:
        return redirect(url_for('index'))
        
    try:
        post_res = supabase.table('posts').select('*, users(name)').eq('id', post_id).execute()
        if not post_res.data:
            flash("존재하지 않는 게시글입니다.")
            return redirect(url_for('index'))
        post = post_res.data[0]

        comments_res = supabase.table('comments').select('*, users(name)').eq('post_id', post_id).order('created_at').execute()
        all_comments = comments_res.data
        
        comments_tree = []
        comments_dict = {c['id']: {**c, 'replies': []} for c in all_comments}
        
        for c in all_comments:
            if c['parent_id']:
                if c['parent_id'] in comments_dict:
                    comments_dict[c['parent_id']]['replies'].append(comments_dict[c['id']])
            else:
                comments_tree.append(comments_dict[c['id']])

        return render_template('post.html', post=post, comments=comments_tree)
    except Exception as e:
        print(f"Error: {e}")
        return redirect(url_for('index'))

@app.route('/post/<int:post_id>/comment', methods=['POST'])
def add_comment(post_id):
    if 'user_id' not in session:
        flash("로그인이 필요합니다.")
        return redirect(url_for('login'))
        
    content = request.form.get('content')
    parent_id = request.form.get('parent_id')
    
    if not parent_id:
        parent_id = None
    else:
        parent_id = int(parent_id)

    try:
        supabase.table('comments').insert({
            'post_id': post_id,
            'user_id': session['user_id'],
            'parent_id': parent_id,
            'content': content
        }).execute()
    except Exception as e:
        flash("댓글 작성 중 오류가 발생했습니다.")
        
    return redirect(url_for('view_post', post_id=post_id))

if __name__ == '__main__':
    app.run(debug=True, port=5001)
