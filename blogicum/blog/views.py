from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.timezone import now
from django.views.generic import CreateView, DeleteView, UpdateView

from core.constants import POSTS_BY_PAGE
from .forms import (
    CommentForm,
    PostForm,
    UserEditForm,
    UserRegistrationForm,
)
from .models import Category, Comment, Post

User = get_user_model()


def base_posts_queryset():
    return Post.objects.select_related('author', 'category', 'location')


def published_posts():
    return base_posts_queryset().filter(
        is_published=True,
        pub_date__lte=now(),
        category__is_published=True,
    )


def with_comments_count(queryset):
    return queryset.annotate(
        comment_count=Count('comments')
    ).order_by('-pub_date')


def paginate(request, queryset):
    paginator = Paginator(queryset, POSTS_BY_PAGE)
    return paginator.get_page(request.GET.get('page'))


def index(request):
    page_obj = paginate(
        request,
        with_comments_count(published_posts()),
    )
    return render(request, 'blog/index.html', {'page_obj': page_obj})


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True
    )
    page_obj = paginate(
        request,
        with_comments_count(published_posts().filter(category=category)),
    )
    return render(request, 'blog/category.html', {
        'category': category,
        'page_obj': page_obj,
    })


def post_detail(request, post_id):
    post = get_object_or_404(base_posts_queryset(), id=post_id)

    can_view_unpublished = request.user == post.author
    if not can_view_unpublished:
        visible = (
            post.is_published
            and post.pub_date <= now()
            and (post.category is None or post.category.is_published)
        )
        if not visible:
            raise Http404

    comments = post.comments.select_related('author')
    form = CommentForm()
    return render(request, 'blog/detail.html', {
        'post': post,
        'comments': comments,
        'form': form,
    })


def profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    posts = base_posts_queryset().filter(author=profile_user)
    if request.user != profile_user:
        posts = posts.filter(
            is_published=True,
            pub_date__lte=now(),
            category__is_published=True,
        )
    page_obj = paginate(request, with_comments_count(posts))
    return render(request, 'blog/profile.html', {
        'profile': profile_user,
        'page_obj': page_obj,
    })


class PostCreateView(LoginRequiredMixin, CreateView):
    model = Post
    form_class = PostForm
    template_name = 'blog/create.html'

    def form_valid(self, form):
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            'blog:profile',
            kwargs={'username': self.request.user.username},
        )


class AuthorOnlyPostMixin(LoginRequiredMixin):
    pk_url_kwarg = 'post_id'
    template_name = 'blog/create.html'

    def dispatch(self, request, *args, **kwargs):
        post = get_object_or_404(Post, id=kwargs['post_id'])
        if post.author != request.user:
            return redirect('blog:post_detail', post_id=post.id)
        return super().dispatch(request, *args, **kwargs)


class PostUpdateView(AuthorOnlyPostMixin, UpdateView):
    model = Post
    form_class = PostForm

    def get_success_url(self):
        return reverse(
            'blog:post_detail',
            kwargs={'post_id': self.object.id},
        )


class PostDeleteView(AuthorOnlyPostMixin, DeleteView):
    model = Post

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = PostForm(instance=self.object)
        return context

    def get_success_url(self):
        return reverse('blog:index')


class CommentCreateView(LoginRequiredMixin, CreateView):
    model = Comment
    form_class = CommentForm
    http_method_names = ('post',)

    def form_valid(self, form):
        post = get_object_or_404(Post, id=self.kwargs['post_id'])
        form.instance.post = post
        form.instance.author = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            'blog:post_detail',
            kwargs={'post_id': self.kwargs['post_id']},
        )


class AuthorOnlyCommentMixin(LoginRequiredMixin):
    pk_url_kwarg = 'comment_id'
    template_name = 'blog/comment.html'

    def dispatch(self, request, *args, **kwargs):
        comment = get_object_or_404(Comment, id=kwargs['comment_id'])
        if comment.author != request.user:
            return redirect(
                'blog:post_detail', post_id=kwargs['post_id']
            )
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        return reverse(
            'blog:post_detail',
            kwargs={'post_id': self.kwargs['post_id']},
        )


class CommentUpdateView(AuthorOnlyCommentMixin, UpdateView):
    model = Comment
    form_class = CommentForm


class CommentDeleteView(AuthorOnlyCommentMixin, DeleteView):
    model = Comment


class UserRegistrationView(CreateView):
    form_class = UserRegistrationForm
    template_name = 'registration/registration_form.html'
    success_url = reverse_lazy('blog:index')


class EditProfileView(LoginRequiredMixin, UpdateView):
    form_class = UserEditForm
    template_name = 'blog/create.html'

    def get_object(self, queryset=None):
        return self.request.user

    def get_success_url(self):
        return reverse(
            'blog:profile',
            kwargs={'username': self.request.user.username},
        )
