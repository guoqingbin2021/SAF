from __future__ import annotations
import enum, re, collections

class Retry0:
    def get_retry_after(self, response: BaseHTTPResponse) -> float | None:
        """Get the value of Retry-After in seconds."""
        retry_after = response.headers.get('Retry-After')
        if retry_after is None:
            return None
        return self.parse_retry_after(retry_after)
    def parse_retry_after(self, retry_after: str) -> float:
        seconds: float
        if re.match('^\\s*[0-9]+\\s*$', retry_after):
            seconds = int(retry_after)
        else:
            retry_date_tuple = email.utils.parsedate_tz(retry_after)
            if retry_date_tuple is None:
                raise InvalidHeader(f'Invalid Retry-After header: {retry_after}')
            retry_date = email.utils.mktime_tz(retry_date_tuple)
            seconds = retry_date - time.time()
        seconds = max(seconds, 0)
        return seconds

class Retry1:
    def get_retry_after(self, response: BaseHTTPResponse) -> float | None:
        """Get the value of Retry-After in seconds."""
        retry_after = response.headers.get('Retry-After')
        if retry_after is None:
            return None
        return self.parse_retry_after(retry_after)
    def parse_retry_after(self, retry_after: str) -> float:
        seconds: float
        if re.match('^\\s*[0-9]+\\s*$', retry_after):
            seconds = int(retry_after)
        else:
            retry_date_tuple = email.utils.parsedate_tz(retry_after)
            if retry_date_tuple is None:
                raise InvalidHeader(f'Invalid Retry-After header: {retry_after}')
            retry_date = email.utils.mktime_tz(retry_date_tuple)
            seconds = retry_date - time.time()
        seconds = max(seconds, 0)
        if seconds > self.retry_after_max:
            seconds = self.retry_after_max
        return seconds

class Specifier0:
    def __hash__(self) -> int:
        return hash(self._canonical_spec)
    @property
    def _canonical_spec(self) -> tuple[str, str]:
        operator, version = self._spec
        if operator == '===' or version.endswith('.*'):
            return (operator, version)
        spec_version = self._require_spec_version(version)
        canonical_version = canonicalize_version(spec_version, strip_trailing_zero=operator != '~=')
        return (operator, canonical_version)
    def _require_spec_version(self, version: str) -> Version:
        """Get spec version, asserting it's valid (not for === operator).

            This method should only be called for operators where version
            strings are guaranteed to be valid PEP 440 versions (not ===).
            """
        spec_version = self._get_spec_version(version)
        assert spec_version is not None
        return spec_version
    def _get_spec_version(self, version: str) -> Version | None:
        """One element cache, as only one spec Version is needed per Specifier."""
        if self._spec_version is not None and self._spec_version[0] == version:
            return self._spec_version[1]
        version_specifier = coerce_version(version)
        if version_specifier is None:
            return None
        self._spec_version = (version, version_specifier)
        return version_specifier

class Specifier1:
    def __hash__(self) -> int:
        return hash(self._canonical_spec)
    @property
    def _canonical_spec(self) -> tuple[str, str]:
        cached = self._canonical_spec_cache
        if cached is not None:
            return cached
        operator, version = self._spec
        if operator == '===' or version.endswith('.*'):
            result = self._spec
        else:
            canonical = canonicalize_version(self._require_spec_version(version), strip_trailing_zero=operator != '~=')
            result = self._spec if canonical == version else (operator, canonical)
        self._canonical_spec_cache = result
        return result
    def _require_spec_version(self, version: str) -> Version:
        """Get spec version, asserting it's valid (not for === operator).

            This method should only be called for operators where version
            strings are guaranteed to be valid PEP 440 versions (not ===).
            """
        spec_version = self._get_spec_version(version)
        assert spec_version is not None
        return spec_version
    def _get_spec_version(self, version: str) -> Version | None:
        """One element cache, as only one spec Version is needed per Specifier."""
        if self._spec_version is not None and self._spec_version[0] == version:
            return self._spec_version[1]
        version_specifier = coerce_version(version)
        if version_specifier is None:
            return None
        self._spec_version = (version, version_specifier)
        return version_specifier

class Choice0:
    def get_metavar(self, param: Parameter) -> str:
        if param.param_type_name == 'option' and (not param.show_choices):
            choice_metavars = [convert_type(type(choice)).name.upper() for choice in self.choices]
            choices_str = '|'.join([*dict.fromkeys(choice_metavars)])
        else:
            choices_str = '|'.join([str(i) for i in self.choices])
        if param.required and param.param_type_name == 'argument':
            return f'{{{choices_str}}}'
        return f'[{choices_str}]'

class Choice1:
    def get_metavar(self, param: Parameter, ctx: Context) -> str | None:
        if param.param_type_name == 'option' and (not param.show_choices):
            choice_metavars = [convert_type(type(choice)).name.upper() for choice in self.choices]
            choices_str = '|'.join([*dict.fromkeys(choice_metavars)])
        else:
            choices_str = '|'.join([str(i) for i in self._normalized_mapping(ctx=ctx).values()])
        if param.required and param.param_type_name == 'argument':
            return f'{{{choices_str}}}'
        return f'[{choices_str}]'
    def _normalized_mapping(self, ctx: Context | None=None) -> cabc.Mapping[ParamTypeValue, str]:
        """
            Returns mapping where keys are the original choices and the values are
            the normalized values that are accepted via the command line.

            This is a simple wrapper around :meth:`normalize_choice`, use that
            instead which is supported.
            """
        return {choice: self.normalize_choice(choice=choice, ctx=ctx) for choice in self.choices}
    def normalize_choice(self, choice: ParamTypeValue, ctx: Context | None) -> str:
        """
            Normalize a choice value, used to map a passed string to a choice.
            Each choice must have a unique normalized value.

            By default uses :meth:`Context.token_normalize_func` and if not case
            sensitive, convert it to a casefolded value.

            .. versionadded:: 8.2.0
            """
        normed_value = choice.name if isinstance(choice, enum.Enum) else str(choice)
        if ctx is not None and ctx.token_normalize_func is not None:
            normed_value = ctx.token_normalize_func(normed_value)
        if not self.case_sensitive:
            normed_value = normed_value.casefold()
        return normed_value

class NB:
    def __init__(self, alpha=1.0):
        self.alpha = alpha
        self.class_counts = collections.Counter()
        self.feature_counts = collections.defaultdict(collections.Counter)
        self.class_totals = collections.Counter()
    def learn_one(self, x, y):
        """Updates the model with a single observation.

            Parameters
            ----------
            x
                Dictionary of term frequencies.
            y
                Target class.

            """
        self.class_counts.update((y,))
        for f, frequency in x.items():
            self.feature_counts[f].update({y: frequency})
            self.class_totals.update({y: frequency})
