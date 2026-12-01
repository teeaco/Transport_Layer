"""Russian API descriptions shared by live FastAPI docs and YAML exports."""
from copy import deepcopy
import hashlib
import json

from common.models import DescriptionMessage, Review

TEXT = '\n\n'.join([
    'Мы разрабатываем сервис обмена книгами между жителями одного района.',
    'Пользователь размещает книгу и находит интересующее издание поблизости.',
    'Основная аудитория — студенты и молодые семьи, желающие обмениваться книгами.',
    'Встречу для передачи книги участники согласуют самостоятельно.',
    'Успех сервиса оценивается количеством завершённых обменов и отзывами участников.',
])
MESSAGE = {'request_id': '958394fa-c574-4914-934b-42c468595034', 'username': 'Анна',
           'send_time': '2026-11-22T12:00:00.000Z', 'paragraphs_count': 5, 'description': TEXT}
IDENTITY = {k:v for k,v in MESSAGE.items() if k!='description'}
COMMENT = 'Назначение сервиса понятно. Уточните, как определяется район поиска: это сделает описание условий обмена однозначным.'
REVIEW = {**IDENTITY, 'paragraph_number':1, 'comment':COMMENT, 'error':False, 'error_code':None}
FAILURE = {**REVIEW, 'comment':'', 'error':True, 'error_code':'segment_loss'}
SEGMENT = {**IDENTITY, 'paragraph_number':1, 'segment_number':1, 'total_segments':1, 'payload':COMMENT}
MANIFEST = {**IDENTITY, 'paragraph_number':1, 'total_segments':1,
            'sha256':hashlib.sha256(COMMENT.encode('utf-8')).hexdigest(), 'error':False}
FAILED_MANIFEST = {**MANIFEST, 'total_segments':0, 'sha256':hashlib.sha256(b'').hexdigest(), 'error':True}
KEY = {'type':'apiKey', 'in':'header', 'name':'X-Internal-Key',
       'description':'Общий межсервисный ключ INTERNAL_API_KEY из .env, не менее 16 символов. Для просмотра документации ключ не требуется.'}
COOKIE = {'type':'apiKey', 'in':'cookie', 'name':'abzac_session',
          'description':'HttpOnly-сессия создаётся POST /api/sessions. Браузер отправляет cookie автоматически для /api; SameSite=Strict. В Swagger UI самого приложения сначала выполните вход, вручную задавать HttpOnly-cookie не требуется.'}


def ref(name):
    return {'$ref':'#/components/schemas/'+name}


def response(description, schema, example=None, examples=None):
    media = {'schema':ref(schema) if isinstance(schema,str) else schema}
    if example is not None:
        media['example']=deepcopy(example)
    if examples is not None:
        media['examples']={k:{'summary':title,'value':deepcopy(value)} for k,(title,value) in examples.items()}
    return {'description':description, 'content':{'application/json':media}}


def error(text, schema='ErrorResponse'):
    return response(text,schema,{'detail':text})


def body(schema, example=None, examples=None):
    content=response('',schema,example,examples)['content']
    return {'required':True, 'description':'JSON-объект. Неизвестные поля запрещены.', 'content':content}


def object_schema(properties):
    return {'type':'object','additionalProperties':False,'required':list(properties),'properties':properties}


def prepare(spec, level, port):
    spec=deepcopy(spec)
    spec['openapi']='3.1.0'
    spec['servers']=[{'url':'/','description':'Текущий сервер Swagger UI: поддерживает LAN-адрес и изменённый порт'},
                     {'url':f'http://localhost:{port}','description':'Локальный запуск, стандартный порт'},
                     {'url':f'http://127.0.0.1:{port}','description':'Локальный адрес IPv4'}]
    spec.setdefault('components',{}).setdefault('schemas',{})
    spec['components']['securitySchemes']={'InternalKey':deepcopy(KEY)}
    schemas=spec['components']['schemas']
    schemas.setdefault('ErrorResponse',object_schema({'detail':{'type':'string','description':'Пояснение причины ошибки на русском языке.'}}))
    schemas['ErrorResponse']['properties']['detail']['description']='Пояснение причины ошибки на русском языке.'
    for name,schema in schemas.items():
        if name=='HTTPValidationError':
            schema['description']='Ошибка структуры JSON, типов, ограничений полей или межполевой проверки. detail содержит список ошибок с loc, msg и type.'
            schema['properties']['detail']['description']='Список нарушенных ограничений полей и структуры запроса.'
        if name=='ValidationError':
            for field,meaning in {'loc':'Путь к некорректному полю: body, имя поля либо индекс.',
                                  'msg':'Текст сообщения валидатора.', 'type':'Машинный код нарушения ограничения.'}.items():
                schema['properties'][field]['description']=meaning
        if name=='DescriptionMessage':
            schema['description']='Описание из 5–10 непустых абзацев. Разделитель — пустая строка; CRLF нормализуется в LF. paragraphs_count должен совпадать с фактическим числом абзацев. send_time содержит часовой пояс.'
        if name=='Review':
            schema['description']='Комментарий одного абзаца. paragraph_number ≤ paragraphs_count. При error=false comment непустой, error_code отсутствует либо null; при error=true comment пустой, error_code обязателен.'
    spec['externalDocs']={'description':'Учебное задание по сетевым технологиям','url':'https://github.com/iu5git/Networking'}
    return spec


def enrich_service(spec, level):
    """Enrich exactly the registered HTTP API operations, without new routes."""
    port=8080 if level=='transport' else 8000
    spec=prepare(spec,level,port)
    schemas=spec['components']['schemas']
    if 'StatusResponse' in schemas:
        schemas['StatusResponse']['properties']['status']['description']='accepted — задание принято; ok — пакет принят HTTP-обработчиком. HTTP-подтверждение сегмента не доказывает его доставку.'
    for path, methods in spec['paths'].items():
        for method,op in methods.items():
            op['operationId']=level+'_'+path.strip('/').replace('/','_')+'_'+method
            op['parameters']=[p for p in op.get('parameters',[]) if p.get('name','').lower()!='x-internal-key']
            if not op['parameters']:
                op.pop('parameters',None)
            op['security']=[] if path=='/health' else [{'InternalKey':[]}]
            if path!='/health':
                op['responses']['401']=error('Межсервисный ключ отсутствует или неверен.')
                op['responses']['422']=response('Неверный JSON, типы полей или межполевые ограничения.','HTTPValidationError',
                    {'detail':[{'loc':['body','paragraphs_count'],'msg':'Input should be less than or equal to 10','type':'less_than_equal'}]})
    spec['tags']=[{'name':'Состояние','description':'Проверка готовности зависимостей; авторизация не требуется.'}]
    if level=='transport':
        spec['info']['description']=(
            'LLM, вариант 5. Транспортный уровень связывает приложение и агента. '
            'POST /send передаёт описание агенту через POST /analyze. Агент возвращает манифест и отдельные сегменты. '
            'Сегменты с вероятностью 5 % отбрасываются до Kafka; манифест не отбрасывается. '
            'Получатель собирает комментарии каждые 2 секунды по request_id и paragraph_number, проверяет порядок и SHA-256. '
            'После трёх циклов без новых частей неполный комментарий превращается в ошибку. '
            'Готовые результаты отправляются исходящим POST /receive прикладного сервера; при error=true comment пуст. '
            'Эти фоновые операции не являются дополнительными входящими HTTP-методами.\n\n'
            'Служебные страницы: /docs — Swagger UI, /redoc — ReDoc, /openapi.json — данная спецификация. '
            'Параметры LOSS_RATE, ASSEMBLY_INTERVAL и IDLE_CYCLES задаются окружением; штатные значения: 0.05, 2, 3.')
        spec['tags'][:0]=[{'name':'Описание','description':'Передача исходного описания агентному уровню.'},
                         {'name':'Сегменты','description':'Приём манифеста и частей комментария от агента.'}]
        send=spec['paths']['/send']['post']
        send.update(tags=['Описание'], summary='Принять описание и передать агенту', description=(
            'Принимает полное описание и метаданные прикладного уровня. Выполняет POST /analyze агентного уровня '
            'с тем же JSON. HTTP 202 возвращается после подтверждения приёма агентом; генерация комментариев продолжается асинхронно. '
            'Ошибка доставки или отказ агента, включая его 409/429, отображаются здесь как HTTP 502. Повторный запрос с тем же request_id обрабатывается агентом идемпотентно.'))
        send['requestBody']=body('DescriptionMessage',MESSAGE)
        send['responses']['202']=response('Агент подтвердил приём задания. Комментарии поступят позднее.','StatusResponse',{'status':'accepted'})
        send['responses']['502']=error('Агент не принял описание')
        manifest=spec['paths']['/manifest']['post']
        manifest.update(tags=['Сегменты'], summary='Зарегистрировать манифест комментария', description=(
            'Передаётся агентом до сегментов для каждого абзаца. Содержит общее число частей и SHA-256 полного текста в UTF-8. '
            'Записывается в Kafka без искусственной потери. Позволяет обнаружить потерю всех сегментов. '
            'При ошибке LLM: error=true, total_segments=0, sha256 — хеш пустой строки; при успехе error=false и total_segments ≥ 1.'))
        manifest['requestBody']=body('Manifest',examples={'success':('Комментарий готов к передаче',MANIFEST),'generationError':('Ошибка генерации',FAILED_MANIFEST)})
        manifest['responses']['200']=response('Манифест записан в Kafka.','StatusResponse',{'status':'ok'})
        manifest['responses']['503']=error('Kafka недоступна')
        segment=spec['paths']['/transfer']['post']
        segment.update(tags=['Сегменты'], summary='Принять один сегмент комментария', description=(
            'Отдельный POST-запрос для каждого сегмента. Нумерация начинается с 1; segment_number ≤ total_segments. '
            'payload занимает не более 1000 байт UTF-8, символы не разрываются. Ограничение байтов дополнительно проверяется приложением, '
            'поскольку maxLength в JSON Schema измеряет символы. С вероятностью LOSS_RATE пакет отбрасывается до очереди, '
            'но отправитель всё равно получает HTTP 200 и status=ok; признака dropped в ответе нет. '
            'При сохранении пакет записывается в Kafka с ключом request_id:paragraph_number. Дубликаты устраняет сборщик.'))
        segment['requestBody']=body('Segment',SEGMENT)
        segment['responses']['200']=response('HTTP-подтверждение приёма, в том числе при смоделированной потере.','StatusResponse',{'status':'ok'})
        segment['responses']['503']=error('Kafka недоступна')
        schemas['Manifest']['description']='Для одного комментария. paragraph_number ≤ paragraphs_count. error=true допускается ровно при total_segments=0; SHA-256 вычисляется по полному комментарию в UTF-8.'
        schemas['Segment']['description']='Одна часть комментария. Номер абзаца не превышает paragraphs_count; номер сегмента — total_segments. payload ≤1000 байт UTF-8; maxLength=1000 символов не заменяет байтовую проверку.'
        schemas['TransportHealth']=object_schema({
            'status':{'type':'string','enum':['ok'],'description':'Producer и consumer готовы.'},
            'loss_rate':{'type':'number','minimum':0,'maximum':1,'description':'Текущая вероятность потери сегмента.'},
            'interval_seconds':{'type':'number','exclusiveMinimum':0,'description':'Интервал сборки, секунды.'},
            'idle_cycles':{'type':'integer','minimum':1,'maximum':3,'description':'Число циклов без новых сегментов до ошибки.'}})
        success=response('Kafka consumer работает, producer видит тему сообщений.','TransportHealth',
                         {'status':'ok','loss_rate':0.05,'interval_seconds':2,'idle_cycles':3})
        health_description='Проверяет consumer и доступность разделов Kafka. Не проверяет готовность LLM или браузерной сессии.'
        health_error='Kafka недоступна либо consumer остановлен/ещё не готов.'
    else:
        spec['info']['description']=(
            'LLM, вариант 5: отзыв на описание с пояснениями к каждому из 5–10 абзацев. '
            'Агент обращается к локальной Ollama: POST /api/chat с stream=true возвращает NDJSON, '
            'message.content собирается до done=true. Для каждого абзаца формируется отдельный комментарий. '
            'Штатная модель — qwen2.5:3b, около 3 млрд параметров; модель задаётся OLLAMA_MODEL. '
            'Готовый комментарий делится без разрыва символов на части UTF-8 не более 1000 байт. '
            'Агент отправляет транспорту POST /manifest, затем отдельный POST /transfer для каждой части. '
            'Это исходящие вызовы других сервисов, а не входящие маршруты агента.\n\n'
            'Служебные страницы: /docs — Swagger UI, /redoc — ReDoc, /openapi.json — данная спецификация. '
            'GET /health обращается к GET /api/tags локальной Ollama и проверяет наличие выбранной модели.')
        spec['tags'].insert(0,{'name':'Анализ','description':'Асинхронная генерация отдельных комментариев к абзацам.'})
        analyze=spec['paths']['/analyze']['post']
        analyze.update(tags=['Анализ'], summary='Принять описание для анализа локальной LLM', description=(
            'Принимает запрос транспорта и запускает фоновое задание. HTTP 202 подтверждает постановку задания, '
            'а не завершение генерации. Абзацы обрабатываются последовательно; одновременно модель обслуживает одно описание. '
            'При повторе того же request_id с тем же содержимым новое задание не создаётся. При ином содержимом возвращается 409. '
            'Лимит — 10 незавершённых заданий, затем 429. Ошибка Ollama после HTTP 202 передаётся отдельным манифестом '
            'error=true, total_segments=0, после чего агент продолжает остальные абзацы. Поле description трактуется как данные пользователя.'))
        analyze['requestBody']=body('DescriptionMessage',MESSAGE)
        analyze['responses']['202']=response('Задание принято либо ранее принятое идентичное задание подтверждено.','AnalyzeResponse',{'status':'accepted','paragraphs_count':5})
        analyze['responses']['409']=error('request_id уже используется с другим описанием')
        analyze['responses']['429']=error('Очередь агента занята; повторите позже')
        schemas['AnalyzeResponse']['properties']['paragraphs_count']['description']='Число абзацев принятого описания.'
        schemas['AgentHealth']=object_schema({'status':{'type':'string','enum':['ok'],'description':'Ollama доступна и модель загружена.'},
                                              'model':{'type':'string','description':'Имя модели, выбранной OLLAMA_MODEL.'}})
        success=response('Ollama доступна, выбранная модель найдена в /api/tags.','AgentHealth',{'status':'ok','model':'qwen2.5:3b'})
        health_description='Проверяет доступность локальной Ollama и наличие выбранной модели. Генерацию текста не запускает и доставку в Kafka не проверяет.'
        health_error='Ollama или модель qwen2.5:3b недоступны'
    health=spec['paths']['/health']['get']
    health.update(tags=['Состояние'],description=health_description,responses={'200':success,'503':error(health_error)})
    return spec


def install_openapi(app, level):
    """Serve the same enriched contract at /openapi.json and in Swagger UI."""
    original=app.openapi
    cached=None
    def described_openapi():
        nonlocal cached
        if cached is None:
            cached=enrich_service(original(),level)
        return cached
    app.openapi=described_openapi


def application_spec():
    schemas={name:model.model_json_schema(ref_template='#/components/schemas/{model}')
             for name,model in [('DescriptionMessage',DescriptionMessage),('Review',Review)]}
    schemas.update({
        'Login':object_schema({'username':{'type':'string','minLength':1,'maxLength':40,
            'description':'Имя после удаления крайних пробелов — от 1 до 40 символов, без переводов строк.'}}),
        'Input':object_schema({'description':{'type':'string','minLength':1,'maxLength':30000,
            'description':'Описание из 5–10 непустых абзацев; пустая строка разделяет абзацы. Файл .txt читается браузером и передаётся здесь как обычная строка, multipart-загрузка не используется.'}}),
        'StatusResponse':object_schema({'status':{'type':'string','enum':['ok','duplicate','ignored'],'description':'ok — событие обработано; duplicate — повтор абзаца; ignored — сессия/запрос уже отсутствует.'}}),
        'ApplicationHealth':object_schema({'status':{'type':'string','enum':['ok'],'description':'HTTP-сервер готов.'},
                                          'protocol':{'type':'string','enum':['SSE'],'description':'Протокол доставки результатов браузеру.'}}),
    })
    spec=prepare({'openapi':'3.1.0','info':{'title':'Абзац — прикладной уровень HTTP и SSE','version':'1.0.0'},
                  'paths':{},'components':{'schemas':schemas}},'application',8001)
    spec['components']['securitySchemes']['SessionCookie']=deepcopy(COOKIE)
    spec['tags']=[{'name':'Сессии','description':'Ввод имени, завершение работы и очистка истории.'},
                  {'name':'Отзывы','description':'Отправка описания и приём комментария транспорта.'},
                  {'name':'SSE','description':'Доставка результатов браузеру по длительному HTTP-соединению.'},
                  {'name':'Состояние','description':'Готовность прикладного сервера.'}]
    spec['info']['description']=(
        'LLM, вариант 5. Пользователь вводит имя, открывает SSE и отправляет текст из 5–10 абзацев. '
        'Входящее описание передаётся транспорту через POST /send, результаты приходят от транспорта через POST /receive '
        'и доставляются в SSE-поток только сессии, создавшей request_id. Имена пользователей не являются уникальными. '
        'История хранится в памяти текущей сессии; при обновлении страницы или выходе очищается. '
        'Файл .txt браузер читает локально как UTF-8 и отправляет текст через POST /api/send.\n\n'
        'Порядок проверки: POST /api/sessions → GET /api/events (EventSource) → POST /api/send → события review. '
        'При error=true текст комментария не отображается. Для просмотра SSE по мере поступления используйте EventSource или curl -N; '
        'обычная кнопка Execute в Swagger UI может ждать завершения потока.\n\n'
        'Служебные адреса: / — интерфейс приложения, /api-docs/ — Swagger UI, /openapi.json — данная спецификация. '
        'Отсутствуют отдельные HTTP-маршруты для UI-компонентов, локального чтения файла и внутренних функций. '
        'JSON-тело ограничено 128 КБ. Запросы POST/DELETE к /api с Sec-Fetch-Site: cross-site отклоняются (403).')

    def op(path,method,summary,description,tag,responses,request=None,security=None):
        result={'tags':[tag],'summary':summary,'description':description,
                'operationId':'application_'+path.strip('/').replace('/','_')+'_'+method,
                'security':[] if security is None else [{security:[]}], 'responses':responses}
        if request:
            result['requestBody']=request
        spec['paths'].setdefault(path,{})[method]=result
        return result

    login=op('/api/sessions','post','Ввести имя и создать сессию',
        'Удаляет предыдущую сессию этого браузера, создаёт новую и устанавливает HttpOnly-cookie abzac_session с Path=/api и SameSite=Strict. '
        'Крайние пробелы имени удаляются. Число сессий ограничено 100. Имя не является паролем или доказательством личности.',
        'Сессии',{'201':response('Сессия создана; тело содержит нормализованное имя.','Login',{'username':'Анна'}),
                  '400':error('Введите имя от 1 до 40 символов без перевода строки'),
                  '403':error('Межсайтовый запрос запрещён'),'413':error('Неверное тело HTTP-запроса'),
                  '503':error('Достигнут лимит сессий')},body('Login',{'username':'Анна'}))
    login['responses']['201']['headers']={'Set-Cookie':{'description':'Сессионный идентификатор UUID; HttpOnly; SameSite=Strict; Path=/api. Флаг Secure зависит от COOKIE_SECURE.',
        'schema':{'type':'string'},'example':'abzac_session=03a4656d-d46b-4ff4-898c-580195cfa8d2; Path=/api; HttpOnly; SameSite=Strict'}}
    op('/api/sessions/current','delete','Выйти и закрыть SSE',
       'Удаляет текущую сессию, закрывает все её SSE-потоки, удаляет связанные запросы и очищает cookie. Возвращает пустое тело.',
       'Сессии',{'204':{'description':'Сессия удалена, тело отсутствует.'},'401':error('Войдите в приложение'),
                 '403':error('Межсайтовый запрос запрещён')},security='SessionCookie')
    op('/api/send','post','Отправить описание на анализ',
       'Требуется сессия и хотя бы одно открытое SSE-соединение этой сессии. Сервер создаёт UUID и время, вычисляет число абзацев '
       'и отправляет полное сообщение в POST /send транспорта. Одновременно допускается до трёх незавершённых описаний одной сессии. '
       'HTTP 202 содержит исходное сообщение с метаданными; комментарии придут отдельно через SSE.',
       'Отзывы',{'202':response('Запрос передан транспорту. Сохраните request_id для сопоставления событий.','DescriptionMessage',MESSAGE),
                '400':error('Нужно от 5 до 10 абзацев, не более 30 000 символов'),'401':error('Войдите в приложение'),
                '403':error('Межсайтовый запрос запрещён'),'409':error('Дождитесь подключения к потоку событий'),
                '413':error('Неверное тело HTTP-запроса'),'429':error('Дождитесь завершения предыдущих описаний'),
                '502':error('Не удалось передать описание. Проверьте доступность транспорта и агента')},
       body('Input',{'description':TEXT}),'SessionCookie')
    op('/receive','post','Принять комментарий от транспорта',
       'Внутренний callback после сборки одного комментария. Проверяет метаданные исходного запроса и маршрутизирует результат по request_id '
       'в соответствующую сессию, а не по имени. Первый результат абзаца создаёт SSE-событие review; повтор возвращает duplicate. '
       'Если сессия закрыта или запрос потерян при перезапуске, возвращает ignored. Ошибочный комментарий должен иметь пустой comment и заполненный error_code.',
       'Отзывы',{'200':response('Комментарий обработан либо подтверждён без повторного события.','StatusResponse',examples={
           'accepted':('SSE-событие создано',{'status':'ok'}),'duplicate':('Результат абзаца уже получен',{'status':'duplicate'}),
           'ignored':('Запрос или сессия отсутствуют',{'status':'ignored'})}),
           '400':error('Неверная структура результата'),'401':error('Неверный межсервисный ключ'),
           '409':error('Метаданные не совпадают с исходным запросом'),'413':error('Неверное тело HTTP-запроса')},
       body('Review',examples={'comment':('Успешный комментарий',REVIEW),'loss':('Потеря сегментов',FAILURE)}),'InternalKey')
    frame='retry: 1500\nevent: connected\ndata: {}\n\nid: 1\nevent: review\ndata: '+json.dumps(REVIEW,ensure_ascii=False)+'\n\n: heartbeat\n\n'
    events=op('/api/events','get','Получать комментарии через SSE',
       'Длительное соединение text/event-stream. Сначала connected с data={}, затем review с полным объектом Review для каждого абзаца. '
       'У review есть последовательный id в пределах сессии. Last-Event-ID позволяет повторить сохранившиеся события с большим id '
       '(буфер до 200 событий). Heartbeat — комментарий SSE каждые 15 секунд, retry=1500 мс. '
       'Ошибки комментария передаются как review с error=true, отдельного события error нет. При выходе поток закрывается.',
       'SSE',{'200':{'description':'Поток остаётся открытым до выхода, закрытия соединения или завершения сервера.',
                    'headers':{'Cache-Control':{'schema':{'type':'string'},'example':'no-cache, no-transform'},
                               'Connection':{'schema':{'type':'string'},'example':'keep-alive'}},
                    'content':{'text/event-stream':{'schema':{'type':'string','description':'Текст SSE; data события review соответствует схеме Review.'},'example':frame}}},
              '401':error('Войдите в приложение')},security='SessionCookie')
    events['parameters']=[{'in':'header','name':'Last-Event-ID','required':False,'description':'Последний обработанный id review в текущей сессии; при первом подключении не передаётся.',
                           'schema':{'type':'integer','minimum':0},'example':1}]
    op('/health','get','Проверить прикладной сервер',
       'Проверяет HTTP-процесс и сообщает протокол SSE. Не обращается к транспорту, Kafka или Ollama.',
       'Состояние',{'200':response('Прикладной HTTP-сервер готов.','ApplicationHealth',{'status':'ok','protocol':'SSE'})})
    return spec
