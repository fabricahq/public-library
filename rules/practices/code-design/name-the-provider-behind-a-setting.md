---
title: "Name the provider that settings belong to"
whenToRead: "Before planning, adding, changing, or reviewing configuration, environment variables, or startup code for a service that could be provided by more than one vendor, such as email, storage, sign-in, queues, payments, or language models."
impact: "MEDIUM-HIGH"
impactDescription: "Settings that quietly assume one provider spread its details through general code, and make the wrong provider, or none, run in production without an error."
tags: "code-design, configuration, providers, coupling, deployment"
---

## Name the provider that settings belong to

### Overview

When a service could come from more than one provider, choose the provider with a setting that names it, and keep everything specific to that provider in its own module.

### Implementation

- Add one setting that names the provider, such as `EMAIL_PROVIDER=ses`.
  Don't infer it from whether some other setting is present.
- Name each provider's settings for that provider, such as `SES_REGION`.
  Keep settings that any provider would need general, such as `EMAIL_FROM`.
- Read, parse, and check a provider's settings in that provider's module.
  Startup code picks the module by name, and knows nothing more about it.
- Fail at startup when the name is missing or unknown, or when the chosen provider's settings are incomplete.
  Say which setting is wrong.
- Give development and tests a named provider too, such as `EMAIL_PROVIDER=log`, so that sending nothing is a choice someone made.
- Follow the naming that other services in the project already use.

This applies with a single provider as well: the name costs one line, and says what the rest depends on.
It doesn't apply to a plain switch with no provider behind it, or to a dependency that nobody could swap without rewriting the product.

### Rationale

A setting without a provider's name looks general and isn't.
Code that reads it takes on the provider's rules, and each place that does must change when a second provider arrives.

A provider inferred from other settings fails quietly.
One missing variable then turns sending off, or picks another provider, and nothing reports it until someone asks where their message went.

### Examples

#### Application: Sending email

**Incorrect (counterexample):**

```ts
const mailer = env.MAIL_DOMAIN ? new SesMailer(env.MAIL_DOMAIN, env.REGION) : new LogMailer();
```

A typo in `MAIL_DOMAIN` makes production write its email to a log.
`REGION` looks like the application's region, and is really the provider's.

**Correct:**

```ts
// email/index.ts
const providers = { ses: createSesMailer, log: createLogMailer };

export function createMailer(env: Env): Mailer {
  const create = providers[env.EMAIL_PROVIDER as keyof typeof providers];
  if (!create) throw new Error(`EMAIL_PROVIDER must be one of ${Object.keys(providers).join(", ")}`);
  return create(env);
}
```

`createSesMailer` reads and checks `SES_REGION` and `SES_DOMAIN`.
Startup fails with a clear message when something is missing.

### Validation

Search general code, such as startup, configuration, and shared modules, for a provider's name and for rules that only one provider has.
Outside the place that lists the providers, there should be none.

Remove each setting in turn and start the application.
It should refuse to start and name that setting, never start with another provider.
