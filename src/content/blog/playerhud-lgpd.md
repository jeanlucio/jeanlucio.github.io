---
title: "PlayerHUD e LGPD: o que mudou depois do Encontro da Comunidade Moodle"
description: "Um feedback recebido no Encontro da Comunidade Moodle no Brasil virou uma revisão de privacidade no PlayerHUD e em mais de vinte plugins. Veja o que mudou no ranking, nas chaves de IA e no que sai do Moodle."
pubDate: 2026-12-28
heroImage: "/images/playerhud-lgpd.jpg"
category: plugin
tags: [playerhud, moodle, lgpd, privacidade, gamificação, inteligência-artificial]
---

![Ilustração do Huddy, raposa mascote do PlayerHUD, apoiando a pata em um escudo digital translúcido com cadeado, cercado por ícones de troféu com botão de visibilidade, chave dourada protegida em uma bolha, capelo de formatura e nós luminosos de IA](/images/playerhud-lgpd.jpg)

No fim de novembro, apresentei o **PlayerHUD** no **Encontro da Comunidade Moodle no Brasil**, em Florianópolis. Foi uma excelente oportunidade de mostrar o que o plugin faz e ouvir a comunidade. Entre os comentários, um me chamou a atenção: **"Como o PlayerHUD lida com a LGPD?"**

É o tipo de questão que pesa para quem administra um Moodle de verdade. Quem desenvolve pensa primeiro no recurso funcionando. Quem responde pela instituição precisa saber quem vê o nome do estudante, para onde vão os dados e quem consegue desligar o quê.

O Moodle possui recursos nativos de privacidade, que permitem ao usuário solicitar a exportação e a exclusão dos próprios dados. O PlayerHUD adota esses recursos, e eu achava que estava tudo certo. Mas resolvi dar uma lida na LGPD e conferir se o plugin não estava deixando escapar algo que a instituição precisaria controlar.

Então abri o código e fui conferir ponto por ponto. Boa parte estava em ordem, mas encontrei aspectos que poderiam ser melhorados para dar às instituições mais flexibilidade no cumprimento da LGPD. O resultado foi uma revisão de privacidade no PlayerHUD e em mais de vinte plugins meus, já publicados ou em desenvolvimento.

## Antes de tudo: um plugin não "cumpre" a LGPD

Quem responde pelo cumprimento da LGPD é, em primeiro lugar, a **instituição**. Ela é a controladora, a quem cabem "as decisões referentes ao tratamento de dados pessoais" ([art. 5º, VI](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm#art5vi)): para que eles são usados, com qual base legal, por quanto tempo ficam guardados e como a comunidade é informada. Instalar um plugin não deixa ninguém "adequado à LGPD", e desconfie de quem prometer isso.

O plugin, por outro lado, pode atrapalhar. A lei determina que "os sistemas utilizados para o tratamento de dados pessoais devem ser estruturados de forma a atender aos requisitos de segurança, aos padrões de boas práticas e de governança e aos princípios gerais previstos nesta Lei e às demais normas regulamentares" (art. 49). Se a instituição decide que algo não deve acontecer e o software não oferece como impedir, ela continua responsável, mas fica sem meios de agir, o que pode desestimular a adoção do plugin. Por isso, a pergunta que guiou a revisão foi: **existe alguma decisão que a instituição queira tomar e que o PlayerHUD não deixe?**

Existia, e a revisão mostrou outros pontos a melhorar. Vamos a eles.

## O ranking agora avisa antes de mostrar

Ranking é um dos recursos mais conhecidos da gamificação, e também um dos mais delicados. Há quem se motive ao ver o próprio nome subindo, e há quem prefira que a turma não saiba quantos pontos tem.

O PlayerHUD já permitia sair do ranking. O problema era a ordem das coisas: o estudante aparecia primeiro e descobria depois. Agora é o contrário. Quando ele ganha os primeiros pontos de XP, o Huddy, a raposa mascote do plugin, explica o que os colegas vão ver e já oferece o botão para sair:

<figure>
  <img src="/images/playerhud-aviso-ranking.png" alt="Aviso do PlayerHUD informando que os colegas veem o nome e o XP do estudante no ranking e o nível, XP e itens no perfil do curso, com os botões Sair do ranking e Entendi" width="360" height="572" loading="lazy" />
  <figcaption>O aviso exibido ao estudante nos primeiros pontos de XP.</figcaption>
</figure>

**Até o estudante responder, os colegas não o veem**, nem no ranking nem na seção do PlayerHUD no perfil do curso. Se ele fechar a página sem responder, o aviso volta na próxima visita. Quem sai do ranking pode voltar quando quiser, e o professor continua acompanhando todos, como antes.

O ranking por grupos segue a mesma lógica: conta apenas os estudantes que os colegas podem ver e respeita a visibilidade configurada em cada grupo.

> **Vai atualizar um curso em andamento?** Avise a turma. Como ninguém respondeu ao aviso ainda, o ranking aparece vazio para os estudantes logo após a atualização e vai se preenchendo conforme cada um responde. Nenhum XP é perdido.

## As chaves de IA passaram para o controle da instituição

Os recursos de IA do PlayerHUD são opcionais e voltados ao professor, que pode cadastrar a própria chave de um provedor, como Gemini ou Groq. Isso é prático para quem está em uma escola sem contrato de IA. Só que, se a instituição decidisse que ninguém deveria usar chave pessoal, **não havia como impedir** sem tirar do professor a gestão do bloco inteiro.

Agora a administração do site pode:

- **Desligar as chaves pessoais** no site todo, ou apenas para determinado papel, curso ou bloco
- **Apagar de uma vez todas as chaves pessoais salvas**, em uma página própria que mostra quantas existem por provedor
- **Definir por quanto tempo o log de uso da IA fica guardado** (365 dias por padrão), com limpeza automática
- **Conferir o estado das chaves** no relatório de verificações de segurança do Moodle

A forma de guardar as chaves também mudou. Antes, elas ficavam em texto puro no banco de dados, e as pessoais podiam ir junto em um backup de curso com usuários. Agora são **criptografadas**, e a atualização converte as que já existem. Uma chave que chegue a outro site dentro de um backup não funciona lá. E, quando alguém pede a exportação dos próprios dados, o arquivo informa que existe uma chave salva, sem revelá-la.

A revisão também achou um resto antigo: as primeiras versões do plugin guardavam a chave na configuração do bloco, e ela continuava lá, sem uso, indo para todo backup do curso. A atualização remove esse resíduo.

> **Uma recomendação:** se você usa chaves de IA no PlayerHUD e já compartilhou backups de curso, gere chaves novas no provedor e revogue as antigas. A atualização protege o que está no seu site, mas não alcança arquivos que já saíram dele.

## O que vai para a IA, dito na hora certa

O PlayerHUD **não acrescenta dados de estudantes** ao que envia para a IA: vão o texto do professor e o conteúdo do jogo, como nome do curso, itens e missões. Um teste automatizado confere isso, para que uma mudança futura não quebre essa regra sem ninguém perceber.

Nenhum teste, porém, impede um professor de colar no campo a lista de notas da turma. Para isso, o melhor recurso é avisar no momento certo:

- **Todo formulário de IA informa** que o texto será enviado a um provedor e pede para não incluir dados pessoais de estudantes
- **A política de uso de IA do Moodle** precisa ser aceita antes do primeiro pedido, e o servidor recusa quem não aceitou
- **A opção "Permitir ferramentas de IA para este curso"**, do Moodle 5.1 em diante, vale também para o PlayerHUD: se o curso desligou a IA, ela some do bloco

## A pergunta valia para os outros plugins também

O feedback era sobre o PlayerHUD, mas não faria sentido parar nele. Repeti a revisão em mais de vinte plugins, entre publicados e em desenvolvimento, sempre com as mesmas perguntas: o que ele grava, o que envia para fora, quem vê e por quanto tempo fica guardado?

Em vários não havia nada a mudar. Nos outros já publicados, estas são as principais mudanças:

- **[PlayerWords, PlayerCross e PlayerPuzzle](/playergames/):** o estudante aparece para os colegas como "Estudante anônimo" até ser avisado de que está no ranking, e pode escolher continuar assim. Mantém a posição e os pontos, sem expor o nome
- **[AI Hub](/blog/aihub-o-que-e/):** a central de chaves de IA ganhou a mesma criptografia, a página para apagar as chaves pessoais e a verificação de segurança
- **[Report Unlocker](/blog/report-unlocker-o-que-e/):** uma restrição de acesso pode conter o e-mail ou a matrícula de alguém. Esses valores não são mais enviados ao provedor de IA
- **[StudioLMS Course Builder](/blog/studiolms-course-builder-o-que-e/):** o material de referência que o professor cola no assistente é descartado depois que o curso é criado, e o histórico de geração passou a ter prazo
- **[StudioLMS Course Designer](/blog/studiolms-course-designer-o-que-e/):** vídeos do YouTube e do Vimeo são incorporados no modo que reduz o rastreamento de quem abre a página. Os que já estavam no conteúdo precisam ser inseridos de novo

Nos plugins com IA, valem também os cuidados da seção anterior: a política de uso aceita antes do primeiro pedido e o respeito à opção de IA do curso. Os que ainda estão em desenvolvimento já serão lançados com essas regras.

Por fim, faltava um caminho para quem encontra uma falha de segurança e não quer expô-la em público. Meus projetos agora têm uma [política de segurança](https://github.com/jeanlucio/.github/blob/main/SECURITY.md), com canal privado para relatos e primeira resposta em até 7 dias.

## O que fazer agora

1. **Atualize os plugins.** Se você usa o PlayerHUD com o **PlayerHUD Filter**, atualize os dois juntos
2. **Se for mover o site de servidor**, leve também a chave de criptografia do Moodle (pasta `secret/key` do diretório de dados). Sem ela, as chaves de IA precisam ser cadastradas de novo
3. **Converse com o encarregado de dados da instituição.** Três perguntas já rendem uma boa reunião: professores podem usar chave pessoal de IA? Por quanto tempo guardar o log? Como vamos apresentar o ranking às turmas?

Para levar a essa conversa:

- [Documentação de segurança e privacidade do PlayerHUD](https://jeanlucio.github.io/moodle-block_playerhud/pt/security)
- [Histórico completo de mudanças](https://github.com/jeanlucio/moodle-block_playerhud/blob/main/CHANGES.md)
- [PlayerHUD no Moodle Marketplace](https://marketplace.moodle.com/plugins/block_playerhud)

---

Obrigado a quem assistiu à apresentação e levantou o assunto. Uma conversa de evento acabou melhorando plugins que nem estavam na palestra, e isso é uma das coisas de que mais gosto no software livre. Se a sua instituição tem uma necessidade de privacidade que os plugins ainda não atendem, me conte: a próxima versão pode começar aí.

*Referência: BRASIL. [Lei nº 13.709, de 14 de agosto de 2018](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm). Lei Geral de Proteção de Dados Pessoais (LGPD), em especial os arts. 5º, 6º, 7º, 9º, 15, 16, 46 e 49. Este post explica decisões de desenvolvimento e não substitui orientação jurídica.*
