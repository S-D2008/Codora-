# ai_models.py
# Codora's built-in "AI" standard library.
#
# Honesty note up front: there is no bundled large language model here
# — that's not something a small language runtime can realistically
# ship. What IS here is real, small, from-scratch machine learning
# that runs 100% locally with no network call, no API key, and no
# external dependency:
#
#   - NaiveBayesTextModel  — a real Naive Bayes text classifier
#     (bag-of-words, Laplace-smoothed), trainable on your own labeled
#     examples (spam/not-spam, positive/negative, topic tags, etc.)
#   - MarkovTextModel      — a real word-level Markov chain text
#     generator, trainable on any corpus you give it.
#
# Both are genuinely functional, deterministic-where-it-matters (the
# classifier), and fast — not a mock, not a stub, not a wrapper around
# a service that doesn't exist. If you want to plug in a *real* hosted
# LLM instead, see the "Bring your own model" note in README.md — the
# builtins below are designed so a host embedding Codora could add an
# `ai_provider`-style hook the same way sandbox.py's Capabilities work
# for file I/O, without changing any Codora-level syntax.

import math
import re
import random


def tokenize(text):
    """Lowercase word tokens, punctuation stripped — used by the classifier."""
    return re.findall(r"[a-z0-9']+", text.lower())


def tokenize_preserve(text):
    """Whitespace-split, casing/punctuation kept — used by the Markov generator
    so generated text reads naturally instead of being all-lowercase."""
    return text.split()


class NaiveBayesTextModel:
    """
    A real Naive Bayes text classifier: P(label | text) via
    P(label) * product(P(word | label)), bag-of-words, Laplace
    (add-one) smoothing so unseen words don't zero out a class.
    """
    def __init__(self):
        self.class_word_counts = {}   # label -> {word: count}
        self.class_doc_counts = {}    # label -> number of training docs
        self.vocab = set()
        self.total_docs = 0
        self.trained = False

    def train(self, texts, labels):
        if len(texts) != len(labels):
            raise ValueError("ai_train_classifier: texts and labels must be the same length")
        if not texts:
            raise ValueError("ai_train_classifier: needs at least one training example")
        for text, label in zip(texts, labels):
            words = tokenize(str(text))
            self.class_doc_counts[label] = self.class_doc_counts.get(label, 0) + 1
            self.total_docs += 1
            wc = self.class_word_counts.setdefault(label, {})
            for w in words:
                self.vocab.add(w)
                wc[w] = wc.get(w, 0) + 1
        self.trained = True

    def predict(self, text):
        if not self.trained:
            raise ValueError("ai_classify: this model hasn't been trained yet (call ai_train_classifier first)")
        words = tokenize(str(text))
        vocab_size = len(self.vocab) or 1
        best_label, best_score = None, float("-inf")
        for label, doc_count in self.class_doc_counts.items():
            log_prob = math.log(doc_count / self.total_docs)
            wc = self.class_word_counts[label]
            total_words_in_class = sum(wc.values())
            for w in words:
                count = wc.get(w, 0)
                log_prob += math.log((count + 1) / (total_words_in_class + vocab_size))
            if log_prob > best_score:
                best_score = log_prob
                best_label = label
        return best_label


class MarkovTextModel:
    """A real first-order (word-level) Markov chain text generator."""
    def __init__(self):
        self.transitions = {}   # word -> [possible next words]
        self.trained = False

    def train(self, corpus):
        words = tokenize_preserve(str(corpus))
        if len(words) < 2:
            raise ValueError("ai_train_text: corpus needs at least two words")
        for a, b in zip(words, words[1:]):
            self.transitions.setdefault(a, []).append(b)
        self.trained = True

    def generate(self, seed, length):
        if not self.trained:
            raise ValueError("ai_generate_text: this model hasn't been trained yet (call ai_train_text first)")
        length = max(1, int(length))
        current = str(seed)
        out = [current]
        for _ in range(length - 1):
            options = self.transitions.get(current)
            if not options:
                break
            current = random.choice(options)
            out.append(current)
        return " ".join(out)


class AIModelRegistry:
    """Named-model storage shared by the interpreter and the VM — each
    Interpreter/VM instance owns one, so models from different running
    scripts never collide."""
    def __init__(self):
        self._models = {}   # name -> NaiveBayesTextModel | MarkovTextModel

    def train_classifier(self, name, texts, labels):
        model = NaiveBayesTextModel()
        model.train(texts, labels)
        self._models[name] = model

    def classify(self, name, text):
        model = self._get(name, NaiveBayesTextModel, "ai_classify")
        return model.predict(text)

    def train_text(self, name, corpus):
        model = MarkovTextModel()
        model.train(corpus)
        self._models[name] = model

    def generate_text(self, name, seed, length):
        model = self._get(name, MarkovTextModel, "ai_generate_text")
        return model.generate(seed, length)

    def _get(self, name, expected_type, caller):
        model = self._models.get(name)
        if model is None:
            raise ValueError(f"{caller}: no AI model named '{name}' — train one first")
        if not isinstance(model, expected_type):
            raise ValueError(f"{caller}: '{name}' is a {type(model).__name__}, not a {expected_type.__name__}")
        return model
