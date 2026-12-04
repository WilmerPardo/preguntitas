# Base de Conocimiento (KB): Data Mining - Unidad 2

**Contexto Académico:** Universidad Nacional de Loja (UNL) - Carrera de Computación

**Asignatura:** Data Mining

**Unidad 2:** Análisis y técnicas para la exploración de datos

**Resultado de Aprendizaje (R2):** Caracteriza las clases de patrones que pueden ser descubiertos mediante la minería de datos bajo los principios de solidaridad, transparencia, responsabilidad y honestidad.

## 1. Fundamentos del Análisis Exploratorio de Datos (EDA)

El **EDA (Exploratory Data Analysis)** es el proceso crítico inicial de investigar conjuntos de datos para descubrir patrones, detectar anomalías (outliers), probar hipótesis y verificar supuestos mediante estadísticas descriptivas y representaciones gráficas antes del modelado.

### 1.1 Estadística Descriptiva

* **Medidas de Tendencia Central:**

  * **Media (**$\mu$ **o** $\bar{x}$**):** Promedio aritmético. Sensible a valores atípicos (*outliers*).

  * **Mediana:** Valor central que divide los datos ordenados en dos mitades iguales. Robusta frente a *outliers* y distribuciones sesgadas.

  * **Moda:** Valor o categoría con mayor frecuencia absoluta. Única medida aplicable a datos nominales.

* **Medidas de Dispersión (Variabilidad):**

  * **Rango:** Diferencia entre el valor máximo y mínimo ($Max - Min$).

  * **Varianza (**$\sigma^2$ **o** $s^2$**):** Promedio de las desviaciones cuadráticas respecto a la media.

  * **Desviación Estándar (**$\sigma$ **o** $s$**):** Raíz cuadrada de la varianza; expresa la dispersión en las mismas unidades que la variable original.

  * **Rango Intercuartílico (**$IQR$**):** Diferencia entre el tercer y primer cuartil ($IQR = Q_3 - Q_1$). Contiene el $50\%$ central de los datos.

* **Medidas de Forma:**

  * **Asimetría (*Skewness*):** Mide la falta de simetría de la distribución.

    * $Skewness = 0$: Distribución simétrica (ej. Normal).

    * $Skewness > 0$: Sesgo positivo (cola larga hacia la derecha; Media > Mediana).

    * $Skewness < 0$: Sesgo negativo (cola larga hacia la izquierda; Media < Mediana).

  * **Curtosis (*Kurtosis*):** Mide el grado de concentración de los datos alrededor de la media y el peso de las colas.

    * *Mesocúrtica:* Similar a la distribución normal.

    * *Leptocúrtica:* Pico alto y colas pesadas (mayor presencia de valores extremos).

    * *Platicúrtica:* Aplanada y colas ligeras.

### 1.2 Detección de Anomalías (*Outliers*) y Visualización

* **Criterio de Tukey (Boxplot):** Se considera *outlier* a cualquier observación que caiga fuera del intervalo:


  $$
  [Q_1 - 1.5 \times IQR, \quad Q_3 + 1.5 \times IQR]
  $$

* **Puntuación Z (*Z-Score*):** Indica a cuántas desviaciones estándar se encuentra un dato de la media:


  $$
  Z = \frac{x - \mu}{\sigma}
  $$


  *(Valores con* $\vert{}Z\vert{} > 3$ *suelen considerarse atípicos en distribuciones normales).*

* **Gráficos clave en EDA:** Histogramas y KDE (distribución univariada), Boxplots (dispersión y *outliers*), Scatter plots (relación bivariada), Heatmaps (matrices de correlación).

## 2. Correlación y Modelos de Regresión

### 2.1 Análisis de Correlación

* **Correlación de Pearson (**$r$**):** Mide la fuerza y dirección de una relación **lineal** entre dos variables continuas. Rango: $[-1, 1]$. Requiere normalidad y ausencia de *outliers* severos.


  $$
  r = \frac{\sum (x_i - \bar{x})(y_i - \bar{y})}{\sqrt{\sum (x_i - \bar{x})^2 \sum (y_i - \bar{y})^2}}
  $$

* **Correlación de Spearman (**$\rho$**):** Mide relaciones **monótonas** (lineales o no lineales) basándose en los rangos de los datos. Es no paramétrica y robusta ante *outliers*.

### 2.2 Regresión Lineal (Técnica Predictiva - Variable Objetivo Continua)

Modela la relación entre una variable dependiente continua ($y$) y una o más variables independientes ($X$).

* **Ecuación:** $\hat{y} = \beta_0 + \beta_1 x_1 + \beta_2 x_2 + \dots + \beta_n x_n + \epsilon$

* **Supuestos clave:** Linealidad, independencia de los errores, homocedasticidad (varianza constante de los residuos), normalidad de los residuos y ausencia de multicolinealidad (medida con el VIF - *Variance Inflation Factor*).

* **Métricas de Evaluación:**

  * **MSE (Error Cuadrático Medio):** Penaliza fuertemente errores grandes.

  * **RMSE (Raíz del MSE):** En las mismas unidades que $y$.

  * **MAE (Error Absoluto Medio):** Promedio de errores absolutos; robusto ante *outliers*.

  * **Coeficiente de Determinación (**$R^2$**):** Proporción de la varianza de $y$ explicada por el modelo ($0 \le R^2 \le 1$).

### 2.3 Regresión Logística (Técnica Predictiva - Clasificación)

Algoritmo de clasificación binaria (o multiclase mediante *One-vs-Rest* o *Softmax*) que estima la probabilidad de pertenencia a una clase aplicando la **función sigmoide** a una combinación lineal de características:

$$
P(y=1\vert{}X) = \sigma(z) = \frac{1}{1 + e^{-(\beta_0 + \beta^T X)}}
$$

* **Umbral de decisión (*Threshold*):** Por defecto es $0.5$. Si $P \ge 0.5 \rightarrow \text{Clase } 1$; caso contrario $\rightarrow \text{Clase } 0$.

* **Función de costo:** *Log-Loss* (Entropía Cruzada Binaria).

* **Hiperparámetros principales (`LogisticRegression`):**

  * `penalty`: Tipo de regularización para evitar *overfitting* (`l1` Lasso, `l2` Ridge, `elasticnet`, `None`).

  * `C`: Inverso de la fuerza de regularización ($C = 1/\lambda$). Valores pequeños de `C` implican mayor regularización (modelo más simple).

  * `solver`: Algoritmo de optimización (`lbfgs`, `liblinear`, `saga`).

## 3. Árboles de Decisión (*Decision Trees*)

Algoritmo supervisado no paramétrico utilizado tanto para **clasificación** como para **regresión**. Divide el espacio de características de forma recursiva mediante reglas de decisión *if-then-else* formando una estructura jerárquica (nodo raíz, nodos internos de decisión y nodos hoja terminales).

### 3.1 Criterios de División (*Splitting Criteria*)

El algoritmo selecciona en cada nodo la característica y el punto de corte que maximizan la pureza de los nodos hijos (o minimizan la impureza):

* **Índice de Gini (Impureza de Gini):** Mide la probabilidad de clasificar incorrectamente un elemento elegido al azar. Rango: $[0, 0.5]$ para clasificación binaria ($0$ = nodo totalmente puro).


  $$
  Gini = 1 - \sum_{i=1}^{C} (p_i)^2
  $$

* **Entropía y Ganancia de Información (*Information Gain*):** Mide el desorden o incertidumbre en un conjunto de datos.


  $$
  Entropía(S) = -\sum_{i=1}^{C} p_i \log_2(p_i)
  $$

  $$
  Gain(S, A) = Entropía(S) - \sum_{v \in Valores(A)} \frac{\vert{}S_v\vert{}}{\vert{}S\vert{}} Entropía(S_v)
  $$

* **Para Regresión:** Se utiliza la reducción de varianza mediante **MSE** o **MAE**.

### 3.2 Características, Ventajas y Limitaciones

* **Ventajas:** Alta interpretabilidad (caja blanca), no requiere escalado/normalización de datos, maneja variables numéricas y categóricas, captura relaciones no lineales.

* **Limitaciones:** Alta tendencia al sobreajuste (*overfitting*) si crecen sin restricción; alta varianza (pequeños cambios en los datos pueden generar árboles muy distintos); fronteras de decisión ortogonales (paralelas a los ejes).

### 3.3 Hiperparámetros Clave (Control de Poda / *Pre-pruning*)

* `criterion`: Función para medir la calidad de la división (`gini`, `entropy`, `log_loss` en clasificación; `squared_error`, `friedman_mse`, `absolute_error` en regresión).

* `max_depth`: Profundidad máxima del árbol. Controla directamente la complejidad y previene el *overfitting*.

* `min_samples_split`: Número mínimo de muestras requeridas para dividir un nodo interno.

* `min_samples_leaf`: Número mínimo de muestras que debe tener un nodo hoja. Suaviza el modelo.

* `max_features`: Número máximo de características a considerar al buscar la mejor división.

* `ccp_alpha`: Parámetro de complejidad para la poda de costo-complejidad mínima (*Post-pruning*).

## 4. Máquinas de Vectores de Soporte (SVM - *Support Vector Machines*)

Algoritmo supervisado potente para clasificación (SVC) y regresión (SVR) que busca encontrar el **hiperplano óptimo** que separa las clases maximizando el **margen** (distancia) entre el hiperplano y los puntos más cercanos de cada clase, denominados **vectores de soporte**.

### 4.1 Fundamentos Matemáticos y Truco del Kernel

* **Hiperplano de separación:** $w^T x + b = 0$, donde $w$ es el vector normal al hiperplano y $b$ es el sesgo (*bias*).

* **Margen:** Distancia entre los márgenes positivos y negativos dada por $\frac{2}{\Vert{}w\Vert{}}$. Maximizar el margen equivale a minimizar $\frac{1}{2}\Vert{}w\Vert{}^2$.

* **Margen Blando (*Soft Margin*):** Permite ciertos errores de clasificación mediante variables de holgura ($\xi_i$) cuando los datos no son perfectamente separables linealmente.

* **Truco del Kernel (*Kernel Trick*):** Proyecta los datos originales a un espacio dimensional superior $\phi(x)$ donde sí sean linealmente separables, sin calcular explícitamente las coordenadas en ese espacio.

### 4.2 Características, Ventajas y Limitaciones

* **Ventajas:** Muy efectivo en espacios de alta dimensionalidad (incluso cuando $n\_features > n\_samples$), eficiente en memoria (solo usa los vectores de soporte en la función de decisión), versátil gracias a los distintos kernels.

* **Limitaciones:** **Requiere obligatoriamente escalado de características** (`StandardScaler` o `MinMaxScaler`) ya que se basa en distancias; computacionalmente costoso ($O(n^2)$ a $O(n^3)$) con datasets muy grandes; no entrega probabilidades de forma nativa (requiere calibración de Platt, costosa computacionalmente); baja interpretabilidad (caja negra).

### 4.3 Hiperparámetros Clave

* `C` (Parámetro de regularización): Controla el equilibrio (*trade-off*) entre maximizar el margen y minimizar el error de clasificación en entrenamiento.

  * **`C` alto:** Margen estrecho, penaliza fuertemente los errores, intenta clasificar todo correctamente $\rightarrow$ **riesgo de *overfitting***.

  * **`C` bajo:** Margen amplio, tolera más errores/outliers, frontera más suave $\rightarrow$ **riesgo de *underfitting***.

* `kernel`: Función de transformación del espacio:

  * `linear`: Para datos linealmente separables o con muchísimas características (ej. texto).

  * `rbf` (*Radial Basis Function* / Gaussiano): $K(x, x') = \exp(-\gamma \Vert{}x - x'\Vert{}^2)$. Por defecto; ideal para fronteras no lineales complejas.

  * `poly` (Polinómico): $K(x, x') = (\gamma \langle x, x' \rangle + r)^d$. Controlado por el hiperparámetro `degree` ($d$).

  * `sigmoid`: Similar a una red neuronal de dos capas.

* `gamma` ($\gamma$): Define el alcance de influencia de un solo ejemplo de entrenamiento (aplica a `rbf`, `poly`, `sigmoid`).

  * **`gamma` alto:** Alcance corto; la frontera de decisión se ajusta muy cerca de cada punto $\rightarrow$ **riesgo de *overfitting***.

  * **`gamma` bajo:** Alcance largo; muchos puntos influyen en la frontera, generando regiones amplias y suaves $\rightarrow$ **riesgo de *underfitting***.

## 5. Cuadro Comparativo: Árboles de Decisión vs. SVM

| Criterio | Árboles de Decisión | Máquinas de Vectores de Soporte (SVM) |
| ----- | ----- | ----- |
| **Naturaleza del Modelo** | Basado en reglas ortogonales (particiones). | Basado en geometría y distancias (hiperplano). |
| **Preprocesamiento (Escalado)** | **No requiere** normalización ni estandarización. | **Obligatorio** escalar variables numéricas. |
| **Interpretabilidad** | Alta (fácil de visualizar y explicar). | Baja (modelo de caja negra, especialmente con RBF). |
| **Manejo de No Linealidad** | Nativo mediante divisiones jerárquicas. | Mediante el **Truco del Kernel** (`rbf`, `poly`). |
| **Sensibilidad a Outliers** | Moderada (puede crear hojas aisladas para *outliers*). | Sensible si `C` es alto; los *outliers* pueden volverse vectores de soporte. |
| **Alta Dimensionalidad** | Puede sufrir si hay muchas variables irrelevantes. | Excelente desempeño en espacios de alta dimensión. |

## 6. Técnicas Descriptivas (Aprendizaje No Supervisado)

### 6.1 Clustering (Agrupamiento)

Agrupa instancias similares en clústeres sin etiquetas previas (alta similitud intra-clúster y baja similitud inter-clúster).

* **K-Means:** Particiona los datos en $K$ clústeres minimizando la inercia (suma de distancias cuadráticas al centroide). Requiere definir $K$ a priori (método del codo / *Elbow Method* y *Silhouette Score*). Sensible a *outliers* y escalado; asume clústeres esféricos.

* **Clustering Jerárquico (Aglomerativo):** Construye un dendrograma fusionando pares de clústeres según criterios de enlace (*linkage*: `ward`, `complete`, `average`, `single`). No requiere fijar $K$ previamente.

* **DBSCAN:** Basado en densidad (`eps` y `min_samples`). Detecta clústeres de formas arbitrarias e identifica automáticamente puntos de ruido (*outliers*).

### 6.2 Patrones Frecuentes y Reglas de Asociación

Descubre relaciones de co-ocurrencia en bases de datos transaccionales (ej. análisis de cesta de mercado) con formato $X \rightarrow Y$ (Antecedente $\rightarrow$ Consecuente).

* **Algoritmos principales:** *Apriori* (generación de candidatos y poda por propiedad anti-monótona) y *FP-Growth* (usa estructura de árbol FP-Tree, mucho más rápido).

* **Métricas fundamentales:**

  * **Soporte (*Support*):** Frecuencia relativa con la que aparece el conjunto de ítems en total.


    $$
    Support(X \rightarrow Y) = P(X \cup Y) = \frac{\text{Transacciones con } X \text{ e } Y}{\text{Total de transacciones}}
    $$

  * **Confianza (*Confidence*):** Probabilidad condicional de que ocurra $Y$ dado que ocurrió $X$.


    $$
    Confidence(X \rightarrow Y) = P(Y\vert{}X) = \frac{Support(X \cup Y)}{Support(X)}
    $$

  * **Elevación (*Lift*):** Mide cuánto más probable es que ocurra $Y$ cuando ocurre $X$, comparado con su ocurrencia independiente.


    $$
    Lift(X \rightarrow Y) = \frac{Confidence(X \rightarrow Y)}{Support(Y)} = \frac{Support(X \cup Y)}{Support(X) \times Support(Y)}
    $$

    * $Lift = 1$: Independencia estadística (regla inútil).

    * $Lift > 1$: Asociación positiva (complementariedad).

    * $Lift < 1$: Asociación negativa (sustitución).

## 7. Métricas de Evaluación de Modelos de Clasificación

Para problemas supervisados (Regresión Logística, Árboles, SVM):

* **Matriz de Confusión:** $TP$ (Verdaderos Positivos), $TN$ (Verdaderos Negativos), $FP$ (Falsos Positivos - Error Tipo I), $FN$ (Falsos Negativos - Error Tipo II).

* **Exactitud (*Accuracy*):** $\frac{TP + TN}{TP + TN + FP + FN}$. Engañosa en datasets desbalanceados.

* **Precisión (*Precision*):** $\frac{TP}{TP + FP}$. Importante cuando el costo de un Falso Positivo es alto.

* **Sensibilidad / Exhaustividad (*Recall*):** $\frac{TP}{TP + FN}$. Crítica cuando el costo de un Falso Negativo es alto (ej. diagnóstico médico).

* **F1-Score:** Media armónica entre Precisión y Recall: $2 \times \frac{Precision \times Recall}{Precision + Recall}$.

* **Curva ROC y AUC:** Evalúa la capacidad discriminativa del clasificador en todos los umbrales posibles ($AUC = 0.5$ es aleatorio; $AUC = 1.0$ es perfecto).
