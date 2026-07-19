from flask import Flask, render_template, request, redirect, url_for,abort, flash
import smtplib
from flask_bootstrap import Bootstrap5
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column,relationship
from sqlalchemy import Integer, String, Text, ForeignKey
from flask_ckeditor import CKEditor
from datetime import date
# from flask_gravatar import Gravatar
from flask_login import UserMixin, login_user, LoginManager, current_user, logout_user
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from forms import NewPostForm, RegisterForm, LoginForm, CommentForm
from hashlib import md5
import os
from dotenv import load_dotenv

load_dotenv()

MY_EMAIL = os.environ.get("MY_EMAIL")
MY_PASSWORD = os.environ.get("MY_PASSWORD")

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get("FLASK_KEY")
Bootstrap5(app)

# Configure Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)

# CREATE DATABASE
class Base(DeclarativeBase):
    pass
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get("DB_URI", "sqlite:///posts.db")
db = SQLAlchemy(model_class=Base)
db.init_app(app)
ckeditor = CKEditor(app)
# Blog Post table
class BlogPost(db.Model):
    __tablename__ = "blog_posts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(250), unique=True, nullable=False)
    subtitle: Mapped[str] = mapped_column(String(250), nullable=False)
    date: Mapped[str] = mapped_column(String(250), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    img_url: Mapped[str] = mapped_column(String(250), nullable=False)
    author_id: Mapped[int] = mapped_column(Integer,ForeignKey("users.id"))
    author = relationship("User", back_populates="posts")
    comments = relationship("Comment", back_populates="post")

# User table
class User(UserMixin,db.Model):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # posts = Mapped[list["BlogPosts"]] = relationship()
    posts = relationship("BlogPost", back_populates="author")
    comments = relationship("Comment", back_populates="author")

#Comment table
class Comment(UserMixin,db.Model):
    __tablename__ = "comments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    author_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"))
    author = relationship("User", back_populates="comments")
    post_id: Mapped[int] = mapped_column(Integer, ForeignKey("blog_posts.id"))
    post = relationship("BlogPost", back_populates="comments")

with app.app_context():
    db.create_all()

# Create a user_loader callback
@login_manager.user_loader
def load_user(user_id):
    return db.get_or_404(User,user_id)

def admin_only(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if current_user.id != 1:
            return abort(403)
        return f(*args, **kwargs)
    return decorated_function

@app.template_filter()
def gravatar(email, size=100):
    # Default avatar style, can be changed
    default = 'retro'
    # Create an MD5 hash of the email
    digest = md5(email.lower().encode('utf-8')).hexdigest()
    # Build the full Gravatar URL
    return f'https://www.gravatar.com/avatar/{digest}?s={size}&d={default}'

@app.route('/register', methods=["POST","GET"])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        email=form.email.data
        if db.session.execute(db.select(User).where(User.email==email)).scalar():
            flash("You've already signed up with that email, log in instead!")
            return redirect(url_for("login"))
        hash_and_salt_pass = generate_password_hash(form.password.data,method='pbkdf2:sha256',salt_length=8)
        new_user = User(email=email, password=hash_and_salt_pass, name=form.name.data)
        db.session.add(new_user)
        db.session.commit()
        login_user(new_user)
        return redirect(url_for("get_all_posts"))
    return render_template("register.html", form=form)

# Retrieve a user from the database based on their email.
@app.route('/login', methods=["POST","GET"])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data
        user = db.session.execute(db.select(User).where(User.email == email)).scalar()
        if not user:
            flash("That email does not exist, please try again.")
            return redirect(url_for('login'))
        elif not check_password_hash(user.password,form.password.data):
            flash('Password incorrect, please try again.')
            return redirect(url_for('login'))
        else:
            login_user(user)
            return redirect(url_for("get_all_posts"))

    return render_template("login.html", form=form)

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('get_all_posts'))

@app.route('/')
def get_all_posts():
    posts = db.session.execute(db.select(BlogPost)).scalars().all()
    return render_template("index.html", all_posts=posts)

#Allow logged-in users to comment on posts
@app.route('/post/<int:post_id>', methods=["POST","GET"])
def show_post(post_id):
    requested_post = db.get_or_404(BlogPost, post_id)
    comment_form = CommentForm()
    if comment_form.validate_on_submit():
        if current_user.is_authenticated:
            new_cm = Comment(text=comment_form.body.data, author=current_user, post=requested_post)
            db.session.add(new_cm)
            db.session.commit()
        else:
            flash("You need to login or register to comment")
            return redirect(url_for("login"))
    return render_template("post.html", post=requested_post, form=comment_form)

@app.route("/new-post", methods=["POST","GET"])
@admin_only
def add_new_post():
    form = NewPostForm()
    if form.validate_on_submit():
        blog_post = BlogPost(title=form.title.data, subtitle=form.subtitle.data, date=date.today().strftime("%B %d, %Y"),
                             body=form.body.data, author=current_user, img_url=form.img_url.data)
        db.session.add(blog_post)
        db.session.commit()
        return redirect(url_for("get_all_posts"))
    return render_template("make-post.html", form=form)

@app.route("/edit-post/<int:post_id>", methods=["GET", "POST"])
@admin_only
def edit_post(post_id):
    requested_post = db.get_or_404(BlogPost, post_id)
    form = NewPostForm(title=requested_post.title,subtitle=requested_post.subtitle,img_url=requested_post.img_url,
                       author=requested_post.author, body=requested_post.body)
    if form.validate_on_submit():
        requested_post.title = form.title.data
        requested_post.subtitle = form.subtitle.data
        requested_post.body = form.body.data
        requested_post.author = current_user
        requested_post.img_url = form.img_url.data
        db.session.commit()
        return redirect(url_for("show_post",post_id=requested_post.id))
    return render_template("make-post.html", is_edit=True, form = form)

@app.route("/delete/<int:post_id>")
@admin_only
def delete_post(post_id):
    requested_post = db.get_or_404(BlogPost, post_id)
    db.session.delete(requested_post)
    db.session.commit()
    return redirect(url_for("get_all_posts"))

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/contact', methods=["POST", "GET"])
def contact():
    if request.method == "POST":
        data = request.form
        with smtplib.SMTP(os.environ.get("SMTP_ADDRESS"), port=587) as connection:
            connection.starttls()
            connection.login(MY_EMAIL,MY_PASSWORD)
            connection.sendmail(MY_EMAIL, MY_EMAIL,
                                msg=f"Subject:New Message\n\nName: {data['name']}\nEmail: {data['email']}\nPhone: {data['phone']}\nMessage:{data['message']}")
        success_msg = "Successfully sent your message"
        return render_template("contact.html", msg=success_msg)
    else:
        return render_template('contact.html')


if __name__=='__main__':
    app.run(debug=False)