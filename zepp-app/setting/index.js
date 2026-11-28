import { gettext } from 'i18n'

const KEYS = {
  SERVER_URL: 'luciusServerUrl',
  API_TOKEN: 'luciusApiToken',
  LAST_TEST_LOG: 'luciusLastTestLog',
  LAST_ACTIVITY_LOG: 'luciusLastActivityLog',
  TRIGGER_TEST: 'luciusTriggerTest',
}

function readVal(storage, key, fallback) {
  const raw = storage.getItem(key)
  if (raw === null || raw === undefined || raw === '') return fallback
  return `${raw}`
}

function renderCard(children) {
  return View(
    {
      style: {
        backgroundColor: '#FFFFFF',
        borderRadius: '12px',
        padding: '14px',
        marginBottom: '14px',
        border: '1px solid #E5E9F0',
      },
    },
    children.filter(Boolean),
  )
}

function renderTitle(title) {
  return View(
    {
      style: {
        marginBottom: '10px',
      },
    },
    [
      Text(
        {
          bold: true,
          style: {
            fontSize: '15px',
            color: '#0F172A',
          },
        },
        [title],
      ),
    ],
  )
}

function renderInput(label, placeholder, value, onChange) {
  return View(
    {
      style: {
        marginBottom: '10px',
        paddingBottom: '8px',
        borderBottom: '1px solid #F1F5F9',
      },
    },
    [
      TextInput({
        label,
        placeholder,
        value,
        maxLength: 200,
        subStyle: {
          color: '#334155',
          fontSize: '14px',
        },
        onChange,
      }),
    ],
  )
}

AppSettingsPage({
  build(props) {
    const storage = props.settingsStorage
    const serverUrl = readVal(storage, KEYS.SERVER_URL, '')
    const apiToken = readVal(storage, KEYS.API_TOKEN, '')
    const lastTestLog = readVal(storage, KEYS.LAST_TEST_LOG, '')
    const lastActivityLog = readVal(storage, KEYS.LAST_ACTIVITY_LOG, gettext('noActivityYet'))

    return View(
      {
        style: {
          padding: '16px',
          backgroundColor: '#F8FAFC',
        },
      },
      [
        renderCard([
          renderTitle(gettext('serverSection')),
          renderInput(
            gettext('serverUrlLabel'),
            'http://192.168.1.100:8000',
            serverUrl,
            (val) => storage.setItem(KEYS.SERVER_URL, `${val}`.trim()),
          ),
          renderInput(
            gettext('tokenLabel'),
            gettext('tokenPlaceholder'),
            apiToken,
            (val) => storage.setItem(KEYS.API_TOKEN, `${val}`.trim()),
          ),
          View(
            {
              style: {
                marginTop: '6px',
              },
            },
            [
              Button({
                label: gettext('testConnection'),
                style: {
                  width: '100%',
                  borderRadius: '8px',
                  background: '#F59E0B',
                  color: '#0F172A',
                  fontSize: '14px',
                },
                onClick: () => {
                  storage.setItem(KEYS.TRIGGER_TEST, `${Date.now()}`)
                },
              }),
            ],
          ),
          lastTestLog
            ? View(
                {
                  style: {
                    marginTop: '8px',
                  },
                },
                [
                  Text(
                    {
                      style: {
                        fontSize: '12px',
                        color: '#475569',
                      },
                    },
                    [lastTestLog],
                  ),
                ],
              )
            : null,
        ]),

        renderCard([
          renderTitle(gettext('activitySection')),
          Text(
            {
              style: {
                fontSize: '13px',
                color: '#334155',
              },
            },
            [lastActivityLog],
          ),
          View(
            {
              style: {
                marginTop: '8px',
              },
            },
            [
              Text(
                {
                  style: {
                    fontSize: '12px',
                    color: '#64748B',
                  },
                },
                [gettext('lanHint')],
              ),
            ],
          ),
        ]),
      ],
    )
  },
})
